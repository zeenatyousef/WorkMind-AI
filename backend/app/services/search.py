from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, func, cast, bindparam, Float
from sqlalchemy.dialects.postgresql import ARRAY
from datetime import datetime

from app.models.document import Document, DocumentChunk, Embedding
from app.models.project import Project
from app.services.embeddings import EmbeddingService
from app.core.security import get_gemini_api_key

class SearchService:
    @classmethod
    async def hybrid_search(
        cls,
        db: AsyncSession,
        user_id: str,
        query: str,
        api_keys_encrypted: str,
        limit: int = 5,
        project_id: Optional[str] = None,
        source_id: Optional[str] = None,  # Mapped to file/document ID if provided
        file_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Perform hybrid search (keyword + semantic similarity) across ingested document chunks."""
        # 1. Fetch query vector embedding
        gemini_key = get_gemini_api_key(api_keys_encrypted)
        
        query_vector = await EmbeddingService.get_embedding(
            text=query,
            api_key=gemini_key
        )
        
        # 2. Build filters for base queries
        filters_chunk = []
        filters_doc = [Project.user_id == user_id]
        
        if project_id:
            filters_doc.append(Project.id == project_id)
        if source_id:
            filters_doc.append(Document.id == source_id)
        if file_type:
            filters_doc.append(Document.file_type == file_type.lower())
        if start_date:
            filters_doc.append(Document.ingested_at >= start_date)
        if end_date:
            filters_doc.append(Document.ingested_at <= end_date)
            
        # 3. Perform semantic search (Cosine Similarity via custom PL/pgSQL function)
        # We query the database to compute similarity between query_vector and stored embedding_vector arrays
        semantic_query = (
            select(
                DocumentChunk.id.label("chunk_id"),
                DocumentChunk.content,
                DocumentChunk.chunk_index,
                Document.id.label("document_id"),
                Document.name.label("document_name"),
                Document.file_path,
                Document.file_type,
                DocumentChunk.created_at,
                func.cosine_similarity(
                    Embedding.embedding_vector,
                    cast(bindparam("q_vec"), ARRAY(Float))
                ).label("similarity")
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(Project, Document.project_id == Project.id)
            .join(Embedding, Embedding.chunk_id == DocumentChunk.id)
            .where(*filters_chunk, *filters_doc)
            .order_by(text("similarity DESC"))
            .limit(limit * 3)  # Over-fetch for RRF
        )
        
        semantic_result = await db.execute(
            semantic_query,
            {"q_vec": query_vector}
        )
        semantic_rows = semantic_result.mappings().all()
        
        # 4. Perform keyword search (ILIKE and simple match indexing)
        keyword_query_str = f"%{query}%"
        keyword_query = (
            select(
                DocumentChunk.id.label("chunk_id"),
                DocumentChunk.content,
                DocumentChunk.chunk_index,
                Document.id.label("document_id"),
                Document.name.label("document_name"),
                Document.file_path,
                Document.file_type,
                DocumentChunk.created_at
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(Project, Document.project_id == Project.id)
            .where(DocumentChunk.content.ilike(keyword_query_str), *filters_chunk, *filters_doc)
            .limit(limit * 3)
        )
        
        keyword_result = await db.execute(keyword_query)
        keyword_rows = keyword_result.mappings().all()
        
        # 5. Apply Reciprocal Rank Fusion (RRF) to combine results
        rrf_scores = {}
        chunk_details = {}
        
        # Helper to index ranks
        for rank, row in enumerate(semantic_rows):
            chunk_id = row["chunk_id"]
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + (1.0 / (60.0 + rank))
            # Store metadata
            if chunk_id not in chunk_details:
                chunk_details[chunk_id] = {
                    "chunk_id": chunk_id,
                    "document_id": row["document_id"],
                    "document_name": row["document_name"],
                    "file_path": row["file_path"],
                    "file_type": row["file_type"],
                    "content": row["content"],
                    "created_at": row["created_at"],
                    "score": float(row["similarity"])  # Store raw vector similarity as base score
                }
                
        for rank, row in enumerate(keyword_rows):
            chunk_id = row["chunk_id"]
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + (1.0 / (60.0 + rank))
            if chunk_id not in chunk_details:
                chunk_details[chunk_id] = {
                    "chunk_id": chunk_id,
                    "document_id": row["document_id"],
                    "document_name": row["document_name"],
                    "file_path": row["file_path"],
                    "file_type": row["file_type"],
                    "content": row["content"],
                    "created_at": row["created_at"],
                    "score": 0.5  # Base score for keyword-only matches
                }
            else:
                # Boost score if found in both
                chunk_details[chunk_id]["score"] += 0.2
                
        # Sort chunks by RRF score descending
        sorted_chunk_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[:limit]
        
        results = []
        for cid in sorted_chunk_ids:
            results.append(chunk_details[cid])
            
        return results
