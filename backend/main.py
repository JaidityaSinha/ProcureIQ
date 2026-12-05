
import pymupdf as fitz
import groq
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from app.services.pdf_extractor import extract_pdf_content
from app.agents.bid_agent.extractor import extract_quotation
from app.services.evidence_validator import validate_evidence
from app.services.financial_validator import validate_financials
from app.schemas.comparison import ComparisonRequest
from app.services.comparison_engine import compare_quotations
from app.schemas.analysis import ComplianceRequest, RiskRequest
from app.services.analysis_engine import assess_compliance, assess_risks
from app.services import repository
from app.schemas.quotation import VendorQuotation
from app.core.config import settings


@asynccontextmanager
async def lifespan(_app):
    repository.init_db()
    yield


app = FastAPI(
    title="ProcureIQ",
    description="AI-powered Procurement Intelligence",
    version="0.5.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["*"],
)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


@app.get("/")
def root():
    index = Path(__file__).resolve().parents[1] / "frontend" / "dist" / "index.html"
    if index.exists():
        return FileResponse(index)
    return {
        "application": "ProcureIQ",
        "status": "running",
        "version": "0.4.0"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


async def process_pdf(file: UploadFile):

    # Validate filename
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported."
        )

    # Read file with size limit
    file_bytes = await file.read(MAX_FILE_SIZE + 1)

    if not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File exceeds 10 MB limit."
        )

    # Validate PDF signature
    if not file_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="Invalid PDF file."
        )

    # Extract PDF content
    try:
        return extract_pdf_content(file_bytes)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except (fitz.FileDataError, RuntimeError):
        raise HTTPException(
            status_code=400,
            detail="Unable to process this PDF."
        )


# -----------------------------------------
# Basic PDF Upload
# -----------------------------------------

@app.post("/api/v1/documents/upload")
async def upload_document(file: UploadFile = File(...)):

    extraction = await process_pdf(file)
    document_id = repository.save_document(file.filename, "processed", extraction=extraction)

    return {
        "document_id": document_id,
        "filename": file.filename,
        "status": "processed",
        "extraction": extraction
    }


# -----------------------------------------
# AI Quotation Extraction
# -----------------------------------------

@app.post("/api/v1/quotations/extract")
async def extract_vendor_quotation(file: UploadFile = File(...)):

    extraction = await process_pdf(file)
    if not settings.GROQ_API_KEY:
        raise HTTPException(status_code=503, detail="Quotation extraction requires GROQ_API_KEY configuration.")

    try:

        quotation = extract_quotation(
            extraction["pages"]
        )

    except groq.APIError as error:

        print(f"Groq Error Type: {type(error).__name__}")

        raise HTTPException(
            status_code=502,
            detail="AI extraction service failed."
        )

    except RuntimeError as error:

        print(f"Extraction failed: {type(error).__name__}")

        raise HTTPException(
            status_code=502,
            detail="AI returned an invalid extraction."
        )

    evidence_errors = validate_evidence(
        quotation,
        extraction["pages"]
    )

    financial_errors = validate_financials(quotation)

    evidence_result = {"valid": len(evidence_errors) == 0, "error_count": len(evidence_errors), "errors": evidence_errors}
    financial_result = {"valid": len(financial_errors) == 0, "error_count": len(financial_errors), "errors": financial_errors}
    document_id = repository.save_document(
        file.filename, "extracted", quotation=quotation.model_dump(),
        evidence=evidence_result, financial=financial_result,
    )

    return {
        "document_id": document_id,
        "filename": file.filename,
        "status": "extracted",
        "quotation": quotation.model_dump(),
        "evidence_validation": evidence_result,
        "financial_validation": financial_result
    }


@app.post("/api/v1/quotations/compare")
async def compare_vendor_quotations(request: ComparisonRequest):
    """Compare supplied quotations or previously extracted quotation IDs."""
    try:
        if request.document_ids:
            quotations = [_quotation_for_id(document_id) for document_id in request.document_ids]
        else:
            quotations = request.quotations
        result = compare_quotations(quotations).model_dump(mode="json")
        for document_id in request.document_ids or []:
            document = repository.get_document(document_id)
            for check_name in ("evidence_validation", "financial_validation"):
                check = (document or {}).get(check_name) or {}
                result["validation_warnings"].extend(
                    f"{document_id}: {check_name}: {warning}"
                    for warning in check.get("errors", [])
                )
        result["validation_warnings"] = list(dict.fromkeys(result["validation_warnings"]))
        repository.save_result("comparisons", result)
        return result
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def _quotation_for_id(document_id: str) -> VendorQuotation:
    document = repository.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail=f"Quotation document {document_id} was not found.")
    if not document["quotation"]:
        raise HTTPException(status_code=422, detail=f"Document {document_id} has no extracted quotation.")
    return VendorQuotation.model_validate(document["quotation"])


@app.get("/api/v1/quotations")
def list_quotations():
    return repository.list_documents()


@app.get("/api/v1/quotations/{document_id}")
def get_quotation(document_id: str):
    result = repository.get_document(document_id)
    if not result:
        raise HTTPException(status_code=404, detail="Quotation document not found.")
    return result


@app.delete("/api/v1/quotations/{document_id}", status_code=204)
def delete_quotation(document_id: str):
    if not repository.delete_document(document_id):
        raise HTTPException(status_code=404, detail="Quotation document not found.")
    return Response(status_code=204)


@app.get("/api/v1/comparisons")
def list_comparisons():
    return repository.list_results("comparisons")


@app.get("/api/v1/comparisons/{comparison_id}")
def get_comparison(comparison_id: str):
    result = repository.get_result("comparisons", comparison_id)
    if not result:
        raise HTTPException(status_code=404, detail="Comparison not found.")
    return result


@app.post("/api/v1/quotations/compliance")
def compliance_review(request: ComplianceRequest):
    quotations = [_quotation_for_id(document_id) for document_id in request.document_ids]
    result = assess_compliance(quotations, request.requirements).model_dump(mode="json")
    repository.save_result("analyses", result)
    return result


@app.post("/api/v1/quotations/risks")
def risk_review(request: RiskRequest):
    quotations, policies = [], []
    for document_id in request.document_ids:
        quotations.append(_quotation_for_id(document_id))
        document = repository.get_document(document_id)
        policies.append({"financial": (document.get("financial_validation") or {}).get("errors", [])})
    result = assess_risks(quotations, policies, request.policy).model_dump(mode="json")
    repository.save_result("analyses", result)
    return result


@app.get("/api/v1/analyses")
def list_analyses():
    return repository.list_results("analyses")


@app.get("/api/v1/analyses/{analysis_id}")
def get_analysis(analysis_id: str):
    result = repository.get_result("analyses", analysis_id)
    if not result:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    return result


@app.get("/{frontend_path:path}", include_in_schema=False)
def frontend_fallback(frontend_path: str):
    """Serve the production Vite app when a frontend build is present."""
    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    requested = (dist / frontend_path).resolve()
    if dist.exists() and requested.is_file() and dist.resolve() in requested.parents:
        return FileResponse(requested)
    if dist.exists() and (dist / "index.html").exists():
        return FileResponse(dist / "index.html")
    raise HTTPException(status_code=404, detail="Not found")
