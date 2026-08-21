import hashlib
import numpy as np
from typing import List, Optional
import asyncio
import google.generativeai as genai
import logging

logger = logging.getLogger("ai_second_brain.embeddings")

class EmbeddingService:
    @staticmethod
    def _generate_fallback_vector(text: str, dimension: int = 768) -> List[float]:
        """Generate a deterministic fallback vector using text hashing for offline/test environments."""
        # Use hashlib to create a deterministic hash of the text
        hasher = hashlib.sha256(text.encode('utf-8'))
        digest = hasher.digest()
        
        # Seed numpy generator with the hash bytes to make it deterministic
        seed = int.from_bytes(digest[:4], byteorder='big')
        rng = np.random.default_rng(seed)
        
        # Generate random float array matching standard normal distribution and normalize it
        vec = rng.standard_normal(dimension)
        vec /= np.linalg.norm(vec) if np.linalg.norm(vec) > 0 else 1.0
        return vec.tolist()

    @classmethod
    async def get_embedding(
        cls, 
        text: str, 
        api_key: Optional[str] = None, 
        model_name: str = "models/text-embedding-004"
    ) -> List[float]:
        """Fetch high-dimensional embedding for a text chunk."""
        if not api_key:
            # Fallback if no key is configured
            logger.warning("No Gemini API key supplied. Falling back to deterministic vector generation.")
            return cls._generate_fallback_vector(text)
            
        try:
            # Run the blocking API call in a separate thread pool to keep FastAPI async loop free
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                None, 
                lambda: cls._call_gemini_api(text, api_key, model_name)
            )
        except Exception as e:
            logger.error(f"Gemini embedding API call failed: {e}. Using fallback vector.")
            return cls._generate_fallback_vector(text)

    @staticmethod
    def _call_gemini_api(text: str, api_key: str, model_name: str) -> List[float]:
        """Synchronous wrapper for google-generativeai API call."""
        genai.configure(api_key=api_key)
        response = genai.embed_content(
            model=model_name,
            contents=text,
            task_type="retrieval_document"
        )
        return response['embedding']
