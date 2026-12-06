
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Installer le compilateur Solidity requis par Web3
RUN python -c "from solcx import install_solc; install_solc('0.8.20')"

COPY . .

EXPOSE 8000 8501 50051

CMD ["streamlit", "run", "dashboard/streamlit_command_center.py", "--server.port=8501", "--server.address=0.0.0.0"]
