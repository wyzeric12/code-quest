"""시험용 미니 Step Functions 실행기. statemachine.asl.json을 그대로 읽어
Task(lambda:invoke)·Choice·Pass·Succeed·Fail·Catch·Retry·ResultSelector·ResultPath를 해석한다.
Parameters 경로가 없을 때는 실제 서비스처럼 잡을 수 없는 States.Runtime으로 실패한다.
실제 서비스의 동작을 모두 흉내 내지는 않는다(시간 제한, 동시성 등은 제외)."""
import copy
import json


def _get(data, path):
    if path == "$":
        return data
    cur = data
    for part in path[2:].split("."):
        cur = cur[part]
    return cur


def _set(data, path, value):
    if path == "$":
        return value
    data = copy.deepcopy(data)
    cur = data
    parts = path[2:].split(".")
    for part in parts[:-1]:
        cur = cur.setdefault(part, {})
    cur[parts[-1]] = value
    return data


def _resolve(tmpl, data):
    if isinstance(tmpl, dict):
        out = {}
        for k, v in tmpl.items():
            if k.endswith(".$"):
                out[k[:-2]] = copy.deepcopy(_get(data, v))
            else:
                out[k] = _resolve(v, data)
        return out
    return tmpl


class TaskFailed(Exception):
    def __init__(self, error, cause=""):
        super().__init__(error)
        self.error, self.cause = error, cause


def run(definition, functions, data):
    """functions: {"${GraderFunctionArn}": callable, ...}. 반환: {status, output|error, path}"""
    state_name, path = definition["StartAt"], []
    while True:
        st = definition["States"][state_name]
        path.append(state_name)
        t = st["Type"]
        if t == "Succeed":
            return {"status": "SUCCEEDED", "output": data, "path": path}
        if t == "Fail":
            return {"status": "FAILED", "error": st.get("Error"), "path": path}
        if t == "Pass":
            data = _set(data, st.get("ResultPath", "$"), copy.deepcopy(st.get("Result", data)))
            state_name = st["Next"]
            continue
        if t == "Choice":
            nxt = st.get("Default")
            for c in st["Choices"]:
                try:
                    if _get(data, c["Variable"]) == c["StringEquals"]:
                        nxt = c["Next"]
                        break
                except (KeyError, TypeError):
                    pass
            state_name = nxt
            continue
        if t == "Task":
            try:
                params = _resolve(st["Parameters"], data)
            except (KeyError, TypeError) as e:
                # 실제 서비스: Parameters 경로를 못 찾으면 States.Runtime. Retry·Catch(States.ALL 포함)로 잡히지 않는다.
                return {"status": "FAILED", "error": "States.Runtime", "cause": f"경로 없음: {e}", "path": path}
            fn = functions[params["FunctionName"]]
            attempts = 0
            while True:
                try:
                    payload = fn(json.loads(json.dumps(params["Payload"])))   # 직렬화 왕복: 실제처럼 JSON만 오감
                    result = {"Payload": payload, "StatusCode": 200}
                    err = None
                except Exception as e:  # noqa: BLE001  Lambda 함수 오류 → 오류 이름은 예외 클래스 이름
                    err = TaskFailed(type(e).__name__, str(e))
                if err is None:
                    break
                retry = next((r for r in st.get("Retry", []) if "States.ALL" in r["ErrorEquals"] or err.error in r["ErrorEquals"]), None)
                attempts += 1
                if retry and attempts <= retry["MaxAttempts"]:
                    continue
                catch = next((c for c in st.get("Catch", []) if "States.ALL" in c["ErrorEquals"] or err.error in c["ErrorEquals"]), None)
                if catch:
                    data = _set(data, catch.get("ResultPath", "$"), {"Error": err.error, "Cause": err.cause})
                    state_name = catch["Next"]
                    break
                return {"status": "FAILED", "error": err.error, "path": path}
            if err is not None:
                continue
            if "ResultSelector" in st:
                result = _resolve(st["ResultSelector"], result)
            data = _set(data, st.get("ResultPath", "$"), result)
            state_name = st["Next"]
            continue
        raise ValueError(f"지원하지 않는 상태 유형: {t}")
