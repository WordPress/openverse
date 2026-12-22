\set airflow_password airflow
\getenv airflow_password AIRFLOW_DB_PASSWORD

CREATE ROLE airflow WITH LOGIN PASSWORD :'airflow_password';
CREATE DATABASE airflow OWNER airflow;
