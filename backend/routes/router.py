from datetime import datetime

from fastapi import APIRouter, status

from models.models import AccountCreate, AccountOut, AnalysisStatus, LoginModel, ResponseModel, AnalysisCreate, AnalysisOut


router = APIRouter(prefix="/api", tags=["API"])


@router.post("/register", response_model=ResponseModel, status_code=status.HTTP_201_CREATED)
async def register(account: AccountCreate):
    # Implement registration logic here
    return ResponseModel(message="User registered successfully", status=status.HTTP_201_CREATED)

@router.post("/login", response_model=ResponseModel)
async def login(credentials: LoginModel):
    # Implement login logic here
    return ResponseModel(message="User logged in successfully", status=status.HTTP_200_OK)

@router.get("/account/{account_id}", response_model=AccountOut)
async def get_account(account_id: int):
    # Implement logic to retrieve account information here
    return AccountOut(id=account_id, full_name="John Doe", email="john.doe@example.com", location="New York")


@router.post("/create_analysis", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED)
async def create_analysis(analysis: AnalysisCreate):
    # Implement analysis creation logic here
    return AnalysisOut(
        id=1,
        user_id=1,
        status=AnalysisStatus.pending,
        created_at=datetime.now(),
        monthly_income=analysis.monthly_income,
        monthly_expenses=analysis.monthly_expenses,
        monthly_debt_payments=analysis.monthly_debt_payments,
        description=analysis.description,
        debts=[],
        savings=[]
    )
