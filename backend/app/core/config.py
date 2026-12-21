
import os

SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "twiggy-genie-local-development-secret-change-before-deployment"
)

ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60
