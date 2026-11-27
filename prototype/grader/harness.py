"""자식 프로세스에서 도는 실행기. 테스트 입력만 받고, 기대값은 모른다.

표준 입력: {"nonce": "...", "func": "sum_even", "inputs": [[...args], ...]}
표준 출력: nonce 한 줄 + 결과 JSON 한 줄 (학생 print는 버퍼로 빼돌려 버린다)
"""
import copy
import io
import json
import sys


def main():
    req = json.loads(sys.stdin.read())
    real_out = sys.stdout
    sink = io.StringIO()
    sys.stdout = sink          # 학생 코드의 print는 여기로 간다
    sys.stderr = sink
    results = []
    try:
        ns = {"__name__": "student"}
        with open("student.py", encoding="utf-8") as f:
            src = f.read()
        exec(compile(src, "student.py", "exec"), ns)   # harness 자신은 검사 대상이 아님
        fn = ns.get(req["func"])
        if not callable(fn):
            results = {"fatal": "FUNCTION_NOT_FOUND"}
        else:
            for args in req["inputs"]:
                a = copy.deepcopy(args)          # 앞 테스트가 입력을 바꿔도 영향 없게
                try:
                    v = fn(*a)
                    try:
                        json.dumps(v)
                        results.append({"ok": True, "value": v})
                    except (TypeError, ValueError):
                        results.append({"ok": False, "error": "UNSERIALIZABLE_RETURN", "repr": repr(v)[:80]})
                except MemoryError:
                    results.append({"ok": False, "error": "MemoryError"})
                except RecursionError:
                    results.append({"ok": False, "error": "RecursionError"})
                except Exception as e:  # noqa: BLE001
                    results.append({"ok": False, "error": type(e).__name__})
    except MemoryError:
        results = {"fatal": "MEMORY_LIMIT"}
    except SystemExit:
        results = {"fatal": "EXITED"}          # sys.exit로 빠져나가도 통과가 아님
    except Exception as e:  # noqa: BLE001
        results = {"fatal": "IMPORT_ERROR", "error": type(e).__name__}
    real_out.write(req["nonce"] + "\n" + json.dumps(results) + "\n")
    real_out.flush()


if __name__ == "__main__":
    main()
