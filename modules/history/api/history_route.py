"""History API routes."""

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.dependencies import CurrentUserWithStatusCheck
from core.metadata_dependencies import get_audit_metadata
from core.request_context import AuditableMetadata
from core.schemas.response_models import SuccessResponse
from modules.auth.utilities.policies.policy_enforcer import enforce_policy
from modules.history.schemas import (
    ConversationCreate,
    ConversationDetailResponse,
    ConversationOperationResponse,
    ConversationResponse,
    HadithMessageCreate,
    HadithSearchSave,
    MessageCreate,
    QuranMessageCreate,
    QuranSearchSave,
    SearchOperationResponse,
    TitleUpdateRequest,
)
from modules.history.services.history_service import (
    add_hadith_message,
    add_message_to_conversation,
    add_quran_message,
    create_conversation,
    delete_conversation,
    get_conversation_detail,
    get_hadith_conversations,
    get_quran_conversations,
    get_user_conversations,
    save_hadith_search,
    save_quran_search,
    update_conversation_title,
)

router = APIRouter()


@router.get("/conversations", response_model=SuccessResponse[List[ConversationResponse]])
async def get_conversations(
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Get all conversations for the current user."""
    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="conversation",
        db=db,
        required_permission="read:conversation:owned",
    )
    result = await get_user_conversations(current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.post("/conversations", response_model=SuccessResponse[ConversationResponse])
async def create_conv(
    conversation_data: ConversationCreate,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Create a new conversation."""
    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="conversation",
        db=db,
        required_permission="create:conversation:owned",
    )
    result = await create_conversation(
        conversation_data.conversation_id,
        conversation_data.title,
        current_user.id,
        db,
    )
    return SuccessResponse(data=result, requestId=audit.request_id)


# ============================================================================
# QURAN SEARCH ENDPOINTS
# ============================================================================


@router.get(
    "/conversations/quran-search", response_model=SuccessResponse[List[ConversationResponse]]
)
async def get_quran_convs(
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Get all Quran search conversations for the current user."""
    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="conversation",
        db=db,
        required_permission="read:conversation:owned",
    )
    result = await get_quran_conversations(current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.post("/conversations/quran-search", response_model=SuccessResponse[SearchOperationResponse])
async def save_quran(
    data: QuranSearchSave,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Save a Quran Tafsir search to history."""
    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="conversation",
        db=db,
        required_permission="create:conversation:owned",
    )
    result = await save_quran_search(
        data.query, data.result, current_user.id, db, data.surah, data.ayah
    )
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.post(
    "/conversations/quran-search/{conversation_id}/messages",
    response_model=SuccessResponse[SearchOperationResponse],
)
async def add_quran_msg(
    conversation_id: str,
    message_data: QuranMessageCreate,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Add a new Quran search message to an existing conversation."""
    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="update:conversation:owned",
    )
    result = await add_quran_message(
        conversation_id,
        message_data.query,
        message_data.result,
        current_user.id,
        db,
        message_data.surah,
        message_data.ayah,
    )
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.put(
    "/conversations/quran-search/{conversation_id}/title",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def update_quran_title(
    conversation_id: str,
    title_data: TitleUpdateRequest,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Update Quran search conversation title."""
    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="update:conversation:owned",
    )
    result = await update_conversation_title(conversation_id, title_data.title, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.delete(
    "/conversations/quran-search/{conversation_id}",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def delete_quran_conv(
    conversation_id: str,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Delete a Quran search conversation."""
    await enforce_policy(
        user_id=current_user.id,
        action="delete",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="delete:conversation:owned",
    )
    result = await delete_conversation(conversation_id, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


# ============================================================================
# HADITH SEARCH ENDPOINTS
# ============================================================================


@router.get(
    "/conversations/hadith-search", response_model=SuccessResponse[List[ConversationResponse]]
)
async def get_hadith_convs(
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Get all Hadith search conversations for the current user."""
    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="conversation",
        db=db,
        required_permission="read:conversation:owned",
    )
    result = await get_hadith_conversations(current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.post(
    "/conversations/hadith-search", response_model=SuccessResponse[SearchOperationResponse]
)
async def save_hadith(
    data: HadithSearchSave,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Save a Hadith search to history."""
    await enforce_policy(
        user_id=current_user.id,
        action="create",
        resource_type="conversation",
        db=db,
        required_permission="create:conversation:owned",
    )
    result = await save_hadith_search(
        data.query, data.result, current_user.id, db, data.narrator, data.topic
    )
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.post(
    "/conversations/hadith-search/{conversation_id}/messages",
    response_model=SuccessResponse[SearchOperationResponse],
)
async def add_hadith_msg(
    conversation_id: str,
    message_data: HadithMessageCreate,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Add a new Hadith search message to an existing conversation."""
    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="update:conversation:owned",
    )
    result = await add_hadith_message(
        conversation_id,
        message_data.query,
        message_data.result,
        current_user.id,
        db,
        message_data.narrator,
        message_data.topic,
    )
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.put(
    "/conversations/hadith-search/{conversation_id}/title",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def update_hadith_title(
    conversation_id: str,
    title_data: TitleUpdateRequest,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Update Hadith search conversation title."""
    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="update:conversation:owned",
    )
    result = await update_conversation_title(conversation_id, title_data.title, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.delete(
    "/conversations/hadith-search/{conversation_id}",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def delete_hadith_conv(
    conversation_id: str,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Delete a Hadith search conversation."""
    await enforce_policy(
        user_id=current_user.id,
        action="delete",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="delete:conversation:owned",
    )
    result = await delete_conversation(conversation_id, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


# ============================================================================
# GENERIC CONVERSATION ENDPOINTS
# ============================================================================


@router.get(
    "/conversations/{conversation_id}", response_model=SuccessResponse[ConversationDetailResponse]
)
async def get_conversation(
    conversation_id: str,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Get a specific conversation with all messages."""
    await enforce_policy(
        user_id=current_user.id,
        action="read",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="read:conversation:owned",
    )
    result = await get_conversation_detail(conversation_id, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def add_message(
    conversation_id: str,
    message_data: MessageCreate,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Add a message to an existing conversation."""
    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="update:conversation:owned",
    )
    result = await add_message_to_conversation(
        conversation_id,
        message_data.role,
        message_data.content,
        current_user.id,
        db,
        message_data.message_metadata,
    )
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.put(
    "/conversations/{conversation_id}/title",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def update_title(
    conversation_id: str,
    title_data: TitleUpdateRequest,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Update conversation title."""
    await enforce_policy(
        user_id=current_user.id,
        action="update",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="update:conversation:owned",
    )
    result = await update_conversation_title(conversation_id, title_data.title, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)


@router.delete(
    "/conversations/{conversation_id}",
    response_model=SuccessResponse[ConversationOperationResponse],
)
async def delete_conv(
    conversation_id: str,
    current_user: CurrentUserWithStatusCheck,
    db: AsyncSession = Depends(get_db),
    audit: AuditableMetadata = Depends(get_audit_metadata),
):
    """Delete a conversation and all its messages."""
    await enforce_policy(
        user_id=current_user.id,
        action="delete",
        resource_type="conversation",
        resource_id=conversation_id,
        db=db,
        required_permission="delete:conversation:owned",
    )
    result = await delete_conversation(conversation_id, current_user.id, db)
    return SuccessResponse(data=result, requestId=audit.request_id)
