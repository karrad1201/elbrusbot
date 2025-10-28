from setuptools import setup, find_packages

setup(
    name="elbrusvpn",
    version="1.0.0",
    packages=find_packages(),
    install_requires=[
        "fastapi",
        "uvicorn",
        "aiogram",
        "aiodns",
        "aiohttp",
        "pydantic",
        "SQLAlchemy==2.0.30",
        "aiomysql==0.2.0",
        "python-dotenv"
    ],
    python_requires=">=3.11",
) 