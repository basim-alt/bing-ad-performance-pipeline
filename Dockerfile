FROM apache/airflow:2.11.0-python3.12
RUN pip install --no-cache-dir "PyMySQL[rsa]==1.1.2"
WORKDIR /project
COPY dags /project/dags
COPY run.py /project/
COPY tests /project/tests
ENV PYTHONPATH=/project/dags AIRFLOW__CORE__DAGS_FOLDER=/project/dags AIRFLOW__CORE__LOAD_EXAMPLES=False
CMD ["bash", "-ec", "airflow db migrate && python run.py"]
