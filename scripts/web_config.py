"""웹 화면(app/web/config.js)을 실제 API와 모의 모드 사이에서 바꾼다 (docs/release-v1.md 3단계).

  python scripts/web_config.py --stack cq-dev       # 배포 출력 ApiUrl을 읽어 API_BASE에 넣고 실제 API 모드로
  python scripts/web_config.py --stack cq-dev --cloudfront   # 출력 CloudFrontUrl(https, 화면과 같은 출처)을 API_BASE로 (보완 14)
  python scripts/web_config.py --url https://….execute-api.ap-northeast-2.amazonaws.com/dev
  python scripts/web_config.py --mock               # 모의 모드로 되돌림 (API_BASE는 그대로)
  python scripts/web_config.py --show               # 지금 설정 보기
  python scripts/web_config.py --url … --file /tmp/x/config.js   # 다른 파일(복사본)을 바꿈 (scripts/publish_web.sh가 씀)
  python scripts/web_config.py --url … --file … --no-mock-query  # 복사본에서 주소 뒤 ?mock= 무시 (게시본, 보완 27 A4)

--stack은 cloudformation:DescribeStacks(읽기 전용)만 부른다. 사람 자격 증명으로 실행한다.
config.js의 다른 줄은 건드리지 않는다. 완전히 처음 상태로: git checkout app/web/config.js
"""
import argparse
import pathlib
import re
import sys

CONFIG = pathlib.Path(__file__).resolve().parent.parent / "app" / "web" / "config.js"
URL_RE = re.compile(r"^https://([a-z0-9]+\.execute-api\.ap-northeast-2\.amazonaws\.com/(dev|prod)"
                    r"|[a-z0-9]+\.cloudfront\.net)$")   # CloudFront는 원본 경로(/dev)를 배포가 붙인다
BASE_LINE = re.compile(r'(API_BASE:\s*")[^"]*(")')
MOCK_LINE = re.compile(r"(const MOCK_DEFAULT = )(true|false)(;)")
QUERY_LINE = re.compile(r"(const ALLOW_MOCK_QUERY = )(true|false)(;)")


def api_url_from_stack(stack, region="ap-northeast-2", key="ApiUrl"):
    import boto3
    outs = boto3.client("cloudformation", region_name=region).describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outs if o["OutputKey"] == key)


def rewrite(text, url=None, mock=None, allow_query=None):
    if url is not None:
        text, n = BASE_LINE.subn(lambda m: m.group(1) + url + m.group(2), text)
        if n != 1:
            raise ValueError("config.js에서 API_BASE 줄을 찾지 못했습니다")
    if mock is not None:
        text, n = MOCK_LINE.subn(lambda m: m.group(1) + ("true" if mock else "false") + m.group(3), text)
        if n != 1:
            raise ValueError("config.js에서 MOCK_DEFAULT 줄을 찾지 못했습니다")
    if allow_query is not None:
        text, n = QUERY_LINE.subn(lambda m: m.group(1) + ("true" if allow_query else "false") + m.group(3), text)
        if n != 1:
            raise ValueError("config.js에서 ALLOW_MOCK_QUERY 줄을 찾지 못했습니다")
    return text


def show(text):
    base = BASE_LINE.search(text).group(0).split('"')[1]
    mock = MOCK_LINE.search(text).group(2)
    return f"API_BASE={base}\nMOCK_DEFAULT={mock} ({'모의' if mock == 'true' else '실제 API'})"


def main(argv=None, path=CONFIG):
    ap = argparse.ArgumentParser(description="웹 화면을 실제 API / 모의 모드로 전환")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--stack", help="배포 스택 이름 (출력 ApiUrl을 읽음)")
    g.add_argument("--url", help="API 주소를 직접")
    g.add_argument("--mock", action="store_true", help="모의 모드로 되돌림")
    g.add_argument("--show", action="store_true")
    ap.add_argument("--file", help="바꿀 config.js (기본: 저장소의 app/web/config.js)")
    ap.add_argument("--cloudfront", action="store_true", help="--stack과 함께: ApiUrl 대신 CloudFrontUrl을 쓴다")
    ap.add_argument("--no-mock-query", action="store_true",
                    help="--url·--stack과 함께: ALLOW_MOCK_QUERY=false (게시본에서 ?mock= 무시)")
    a = ap.parse_args(argv)
    path = pathlib.Path(a.file or path)
    text = path.read_text(encoding="utf-8")
    if a.show:
        print(show(text))
        return 0
    if a.mock:
        if a.no_mock_query:
            ap.error("--no-mock-query는 --url·--stack과 함께 씁니다")
        text = rewrite(text, mock=True)
    else:
        if a.cloudfront and not a.stack:
            ap.error("--cloudfront는 --stack과 함께 씁니다")
        url = (a.url or api_url_from_stack(a.stack, key="CloudFrontUrl" if a.cloudfront else "ApiUrl")).rstrip("/")
        if not URL_RE.match(url):
            print(f"API 주소 형식이 아닙니다: {url}")
            return 2
        text = rewrite(text, url=url, mock=False, allow_query=False if a.no_mock_query else None)
    path.write_text(text, encoding="utf-8")
    print(show(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
