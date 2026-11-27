# sam build (BuildMethod: makefile)가 함수마다 부르는 대상.
# 핸들러가 `from app.common…`으로 import하므로 배포 묶음 안에 app/ 패키지 구조를 그대로 만든다.
# 함수마다 자기 폴더와 필요한 common 모듈만 넣는다 (다른 Lambda 코드, 시험, web/은 넣지 않음).
# boto3는 Lambda 런타임에 들어 있어 따로 묶지 않는다.

COMMON_AWS = common/__init__.py common/aws.py common/dynamo.py common/scoring.py

define pack
	mkdir -p $(ARTIFACTS_DIR)/app/common $(ARTIFACTS_DIR)/app/$(1)
	cp __init__.py $(ARTIFACTS_DIR)/app/
	cp $(2) $(ARTIFACTS_DIR)/app/common/
	cp $(1)/*.py $(ARTIFACTS_DIR)/app/$(1)/
endef

build-QueryFunction:
	$(call pack,query,$(COMMON_AWS))

build-IntakeFunction:
	$(call pack,intake,$(COMMON_AWS) common/codecheck.py)

build-GraderFunction:
	$(call pack,grader,common/__init__.py common/codecheck.py)

build-HintFunction:
	$(call pack,hint,$(COMMON_AWS))

build-RecordFunction:
	$(call pack,record,$(COMMON_AWS))
