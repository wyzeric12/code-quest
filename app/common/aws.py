"""boto3 클라이언트와 환경변수. Lambda 실행 환경이 AWS_REGION을 넣어 준다(없으면 서울)."""
import os


def client(service):
    import boto3
    return boto3.client(service, region_name=os.environ.get("AWS_REGION", "ap-northeast-2"))


def env(name):
    """필수 환경변수. 없으면 콜드 스타트에서 바로 실패시켜 설정 누락을 숨기지 않는다."""
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"환경변수 {name}가 없습니다")
    return v
