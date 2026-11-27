# 여기서 시작하세요 (윈도우 + WSL 기준)

채점 실행기는 리눅스 전용 기능(`resource`, `setrlimit`)을 쓰고, AWS Lambda도 리눅스에서 돕니다.
그래서 **윈도우에서는 WSL(Ubuntu) 안에서 Claude Code와 시험을 모두 실행**합니다. 윈도우 PowerShell에서 시험을 돌리면 "WSL에서 실행하세요"라는 안내와 함께 멈춥니다.

---

## 1. WSL과 도구 설치 (처음 한 번, 약 20~30분)

**① WSL Ubuntu 24.04 설치** — PowerShell을 관리자 권한으로 열고:
```powershell
wsl --install -d Ubuntu-24.04
```
재부팅 후 Ubuntu 창이 뜨면 사용자 이름과 비밀번호를 만듭니다. (Ubuntu 24.04의 기본 Python이 3.12라서 Lambda 런타임과 같습니다)

**② Ubuntu 터미널에서 기본 도구**
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip git unzip
python3 --version    # 3.12.x 이면 OK
```

**③ Claude Code** (공식 설치 명령, https://code.claude.com/docs/en/quickstart)
```bash
curl -fsSL https://claude.ai/install.sh | bash
claude --version
```
처음 `claude`를 실행하면 브라우저로 로그인합니다 (Claude Pro 이상 구독 또는 Console 계정 필요).

**④ AWS CLI v2와 SAM CLI** (B 담당자 필수, A는 작업 05부터)
- AWS CLI: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html (Linux x86_64 항목)
- SAM CLI: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html (Linux 항목)
- 로그인: `aws configure sso` 또는 개발용 IAM 사용자 (루트 계정 키 금지). 키는 `~/.aws/`에만 두고 저장소에 넣지 않습니다.

---

## 2. 프로젝트 폴더를 WSL로 가져오기

윈도우의 `C:\Users\<사용자>\source\code-quest` 에 이 폴더가 있습니다. WSL 안으로 한 번 복사해서 거기서 작업하세요 (윈도우 폴더에서 바로 작업하면 느립니다).
```bash
cp -r /mnt/c/Users/<윈도우사용자이름>/source/code-quest ~/
cd ~/code-quest
python3 prototype/tests/test_grader.py    # "실패 0건 / 전체 22건" 이 나오면 준비 완료
```
VS Code로 보려면 `code .` (VS Code의 WSL 확장이 필요합니다).

## 3. GitHub 저장소

1. github.com에서 비공개 저장소 `code-quest`를 만들고 팀원을 초대합니다 (README 없이 빈 저장소로).
2. WSL에서:
```bash
cd ~/code-quest
git init -b main && git add . && git commit -m "시작 키트: 설계, 명세 초안, 작업 지시서, 프로토타입"
git remote add origin https://github.com/<계정>/code-quest.git
git push -u origin main
```
push할 때 GitHub 로그인이 필요합니다 (GitHub CLI `gh auth login` 또는 개인 액세스 토큰).
3. 팀원은 `git clone` 으로 받아서 2번의 시험 명령까지 확인합니다.

---

## 4. Claude Code로 작업하기

```bash
cd ~/code-quest
claude
```
처음 열면 이 폴더를 신뢰할지 묻습니다. 신뢰해야 `.claude/settings.json`의 허용 규칙이 적용됩니다.

**작업은 번호 하나씩:**
```
/task 01
```
- `/task NN` : `docs/tasks/NN-*.md` 하나를 진행합니다. 먼저 바꿀 내용을 말하고, "진행"이라고 하면 시작합니다.
- `/check` : 전체 시험과 설계 규칙 위반을 점검만 합니다. 작업이 끝날 때마다 한 번씩 돌리세요.

**작업이 끝날 때마다 사람이 할 일**
1. 보고된 시험 결과를 직접 다시 확인: `python3 -m pytest -q` (작업 01 이후)
2. `git diff`로 바뀐 내용 훑어보기 → 이해 안 되는 부분은 Claude Code에게 "이 부분 설명해 줘"
3. 커밋 (`git commit`은 Claude Code가 물어보고 실행) → push는 직접
4. 팀원에게 1분 설명 (교수님 질의 대비)

## 5. Claude Code가 하지 못하게 막아 둔 것 (`.claude/settings.json`)

| 막음 (deny) | 물어봄 (ask) | 묻지 않고 실행 (allow) |
|---|---|---|
| `git push`, `sam deploy`·`delete`·`sync`, 스택·버킷·테이블 삭제, `aws iam`, `.env`·`~/.aws` 읽기 | 그 밖의 `aws` 명령, `git commit`, `pip install` | `pytest`, 프로토타입 시험, `sam validate`·`build`, `git status`·`diff`·`log` |

이 규칙은 실수를 막는 안전장치이지 완벽한 보안 장치는 아닙니다. 배포와 삭제는 항상 사람이 직접 하세요.

---

## 6. 담당과 순서

| 순서 | 팀원 B (백엔드·클라우드·보안) | 팀원 A (AI·데이터·화면) |
|---|---|---|
| 오늘 | 1~3번 준비, `/task 01` | 1~2번 준비, Bedrock 사용 신청·호출 확인 (`docs/tasks/00-human-setup.md`) |
| 다음 | 둘이 `docs/specs/` 초안 검토 → 맨 위 "초안" 표시 삭제 | (같이) |
| 이어서 | `/task 02` → `03` → `04`(채점 Lambda AWS 검증) → `07` → `08` | 손으로 만든 문제 5개 → `/task 05` → `06` → `09` |

막히면 이 폴더에서 Claude Code에게 상황을 그대로 말하세요. 예: "작업 04에서 스모크 시험이 3번(무한 루프)만 실패해. 로그는 이거야: …"
