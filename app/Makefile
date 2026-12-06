# sam build (BuildMethod: makefile)가 함수마다 부르는 대상.
# 핸들러가 `from app.common…`으로 import하므로 배포 묶음 안에 app/ 패키지 구조를 그대로 만든다.
# 함수마다 자기 폴더와 필요한 common 모듈만 넣는다 (다른 Lambda 코드, 시험, web/은 넣지 않음).
# boto3는 Lambda 런타임에 들어 있어 따로 묶지 않는다.
#
# make가 도는 위치는 함수마다 다르다.
#   - 대부분: app/ 복사본 안 (CodeUri ../app)
#   - 힌트: 저장소 맨 위 복사본 (ProjectRootDirectory .. — prompts/가 app/ 밖에 있어서)
# 그래서 app/ 기준 경로 앞에 붙일 접두사 A를 실행 위치에 맞게 고른다.
A := $(if $(wildcard app/__init__.py),app/,)

COMMON_AWS = common/__init__.py common/aws.py common/dynamo.py common/scoring.py common/obs.py

define pack
	mkdir -p $(ARTIFACTS_DIR)/app/common $(ARTIFACTS_DIR)/app/$(1)
	cp $(A)__init__.py $(ARTIFACTS_DIR)/app/
	cp $(addprefix $(A),$(2)) $(ARTIFACTS_DIR)/app/common/
	cp $(A)$(1)/*.py $(ARTIFACTS_DIR)/app/$(1)/
endef

build-QueryFunction:
	$(call pack,query,$(COMMON_AWS))

build-IntakeFunction:
	$(call pack,intake,$(COMMON_AWS) common/codecheck.py)

build-GraderFunction:
	$(call pack,grader,common/__init__.py common/codecheck.py common/obs.py)

# 힌트 함수는 저장소 맨 위 prompts/의 시스템 프롬프트도 넣는다 (묶음 안 /var/task/prompts/).
build-HintFunction:
	$(call pack,hint,$(COMMON_AWS))
	mkdir -p $(ARTIFACTS_DIR)/prompts
	cp $(A)../prompts/hint-v*.txt $(ARTIFACTS_DIR)/prompts/

build-RecordFunction:
	$(call pack,record,$(COMMON_AWS))

# 피드백 함수: 로그·지표(obs)만 쓴다. 묶음은 다른 함수와 같은 공통 모듈(AWS 모듈은 import하지 않음)
build-FeedbackFunction:
	$(call pack,feedback,$(COMMON_AWS))

# 팩토리 함수(오프라인): 저장소 맨 위 factory/의 생성·게이트 코드와 prompts/gen-v1.txt를 넣는다.
# 채점 코드(app/grader)는 넣지 않는다 → 이 함수는 코드를 직접 실행할 수 없고, 게이트는 채점 Lambda를 호출한다.
# 승인 스크립트(factory/approve.py)도 넣지 않는다 → approved로 바꾸는 코드가 묶음에 없다.
build-FactoryFunction:
	$(call pack,factory,$(COMMON_AWS) common/codecheck.py)
	mkdir -p $(ARTIFACTS_DIR)/factory $(ARTIFACTS_DIR)/prompts
	cp $(A)../factory/__init__.py $(A)../factory/gate.py $(A)../factory/generate.py $(ARTIFACTS_DIR)/factory/
	cp $(A)../prompts/gen-v1.txt $(ARTIFACTS_DIR)/prompts/
