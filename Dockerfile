FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core/ ./core/
COPY chat/ ./chat/
COPY frontend/ ./frontend/
RUN useradd --create-home chat
USER chat
EXPOSE 8005
CMD ["python","-m","uvicorn","core.main:app","--host","0.0.0.0","--port","8005"]
