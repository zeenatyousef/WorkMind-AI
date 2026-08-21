from typing import Any, List
from fastapi import APIRouter, Depends, HTTPException, status, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.user import User
from app.models.project import Project, FileMetadata
from app.schemas.project import (
    ProjectCreate, ProjectResponse, ProjectUpdate, 
    FileMetadataCreate, FileMetadataResponse
)
from app.api.deps import get_current_user

router = APIRouter()

@router.get("/", response_model=List[ProjectResponse])
async def list_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """List all projects for the authenticated user."""
    result = await db.execute(
        select(Project)
        .where(Project.user_id == current_user.id)
        .options(selectinload(Project.files))
    )
    projects = result.scalars().all()
    return projects


@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_in: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Create a new manual project."""
    new_project = Project(
        user_id=current_user.id,
        name=project_in.name,
        description=project_in.description,
        root_path=project_in.root_path
    )
    db.add(new_project)
    await db.commit()
    await db.refresh(new_project)
    
    # Reload with files list
    result = await db.execute(
        select(Project)
        .where(Project.id == new_project.id)
        .options(selectinload(Project.files))
    )
    return result.scalars().first()


@router.get("/{id}", response_model=ProjectResponse)
async def get_project(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Fetch details of a specific project."""
    result = await db.execute(
        select(Project)
        .where(Project.id == id, Project.user_id == current_user.id)
        .options(selectinload(Project.files))
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found."
        )
    return project


@router.patch("/{id}", response_model=ProjectResponse)
async def update_project(
    id: str,
    project_in: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Modify parameters of an existing project (e.g. description, rename)."""
    result = await db.execute(
        select(Project)
        .where(Project.id == id, Project.user_id == current_user.id)
        .options(selectinload(Project.files))
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found."
        )
    
    # Update fields
    if project_in.name is not None:
        project.name = project_in.name
    if project_in.description is not None:
        project.description = project_in.description
    if project_in.root_path is not None:
        project.root_path = project_in.root_path
        
    await db.commit()
    await db.refresh(project)
    return project


@router.delete("/{id}")
async def delete_project(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Response:
    """Delete a project and un-group its associations."""
    result = await db.execute(
        select(Project)
        .where(Project.id == id, Project.user_id == current_user.id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found."
        )
    
    await db.delete(project)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{id}/files", response_model=FileMetadataResponse, status_code=status.HTTP_201_CREATED)
async def create_project_file(
    id: str,
    file_in: FileMetadataCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """Register a new tracked file metadata under a project."""
    project_result = await db.execute(
        select(Project).where(Project.id == id, Project.user_id == current_user.id)
    )
    project = project_result.scalars().first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found."
        )
        
    new_file = FileMetadata(
        project_id=project.id,
        path=file_in.path,
        name=file_in.name,
        extension=file_in.extension,
        size=file_in.size,
        status=file_in.status
    )
    db.add(new_file)
    await db.commit()
    await db.refresh(new_file)
    return new_file


@router.get("/{id}/files", response_model=List[FileMetadataResponse])
async def list_project_files(
    id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Any:
    """List all tracked files under a project."""
    project_result = await db.execute(
        select(Project).where(Project.id == id, Project.user_id == current_user.id)
    )
    project = project_result.scalars().first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found."
        )
        
    files_result = await db.execute(
        select(FileMetadata).where(FileMetadata.project_id == project.id)
    )
    return files_result.scalars().all()
