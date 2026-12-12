FROM python:3.13-slim
WORKDIR /app
COPY app.py bills.py ./
COPY public/ public/
RUN mkdir /data
EXPOSE 8080
CMD ["python", "app.py"]
