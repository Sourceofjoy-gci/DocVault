"""API v1 router."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.workspaces import router as workspaces_router
from app.api.v1.folders import router as folders_router
from app.api.v1.files import router as files_router
from app.api.v1.uploads import router as uploads_router
from app.api.v1.upload_requests import router as upload_requests_router
from app.api.v1.indexing import router as indexing_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.search import router as search_router
from app.api.v1.metadata import router as metadata_router
from app.api.v1.tags import router as tags_router
from app.api.v1.governance import router as governance_router
from app.api.v1.permissions import router as permissions_router
from app.api.v1.comments import router as comments_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.activity import router as activity_router
from app.api.v1.lifecycle import router as lifecycle_router
from app.api.v1.security import router as security_router
from app.api.v1.audit import router as audit_router
from app.api.v1.data_protection import router as data_protection_router
from app.api.v1.disposition import router as disposition_router
from app.api.v1.storage import router as storage_router
from app.api.v1.reports import router as reports_router
from app.api.v1.system import router as system_router
from app.api.v1.api_tokens import router as api_tokens_router
from app.api.v1.webhooks import router as webhooks_router
from app.api.v1.imports import router as imports_router
from app.api.v1.exports import router as exports_router
from app.api.v1.sync import router as sync_router
from app.api.v1.backups import router as backups_router
from app.api.v1.estate_files import router as estate_files_router
from app.api.v1.rbac import router as rbac_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(workspaces_router)
router.include_router(folders_router)
router.include_router(files_router)
router.include_router(uploads_router)
router.include_router(upload_requests_router)
router.include_router(indexing_router)
router.include_router(tasks_router)
router.include_router(search_router)
router.include_router(metadata_router)
router.include_router(tags_router)
router.include_router(governance_router)
router.include_router(permissions_router)
router.include_router(comments_router)
router.include_router(notifications_router)
router.include_router(activity_router)
router.include_router(lifecycle_router)
router.include_router(security_router)
router.include_router(audit_router)
router.include_router(data_protection_router)
router.include_router(disposition_router)
router.include_router(storage_router)
router.include_router(reports_router)
router.include_router(system_router)
router.include_router(api_tokens_router)
router.include_router(webhooks_router)
router.include_router(imports_router)
router.include_router(exports_router)
router.include_router(sync_router)
router.include_router(backups_router)
router.include_router(estate_files_router)
router.include_router(rbac_router)
