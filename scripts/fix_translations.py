"""MBPP 번역 2차 검토(사람 + Codex 교차 검토) 반영: data/mbpp-ko/{id}.json의 title·description만 고친다.

모든 문구는 정답 코드(reference_code)의 실제 동작 기준. 코드·테스트·bug_types는 건드리지 않는다.
사용: python scripts/fix_translations.py data/mbpp-ko [--dry-run]
그다음 factory.seed → factory.gate → approve --register-candidates 를 다시 실행한다.
"""
import argparse
import json
import pathlib

FIX = {
    66: (None, "숫자 리스트 list를 입력받아 0 이상인 원소의 개수를 정수로 반환하는 함수 pos_count(list)를 작성하세요."),
    102: ("파스칼 케이스로 변환하기",
          "스네이크 케이스(snake_case) 문자열 word를 입력받아, 밑줄로 나뉜 각 단어의 첫 글자는 대문자·나머지는 소문자로 바꿔 "
          "이어 붙인 파스칼 케이스(PascalCase) 문자열을 반환하는 함수 snake_to_camel(word)를 작성하세요."),
    138: (None, "0 이상의 정수 n이 2, 4, 8, …처럼 1보다 큰 2의 거듭제곱들의 합으로 나타낼 수 있으면 True, 아니면 False를 "
                "반환하는 함수 is_Sum_Of_Powers_Of_Two(n)을 작성하세요. 0은 True로 봅니다."),
    168: (None, "리스트 a와 값 x를 입력받아 a에서 x가 등장하는 횟수를 정수로 반환하는 함수 frequency(a, x)를 작성하세요."),
    265: (None, "리스트 S와 양의 정수 step을 입력받아, 인덱스 0부터 step - 1까지를 각각 시작 위치로 삼고 step칸 간격으로 "
                "원소를 모은 리스트들을 시작 위치 순서대로 담아 반환하는 함수 list_split(S, step)을 작성하세요. "
                "모을 원소가 없으면 빈 리스트도 그대로 포함합니다."),
    281: (None, "리스트 test_list를 입력받아 모든 원소가 서로 다르면 True, 같은 원소가 하나라도 있으면 False를 반환하는 "
                "함수 all_unique(test_list)를 작성하세요."),
    294: (None, "문자열과 정수로 이루어지고 정수가 하나 이상 들어 있는 리스트 listval을 입력받아 그중 가장 큰 정수를 반환하는 "
                "함수 max_val(listval)을 작성하세요."),
    410: (None, "문자열과 정수로 이루어지고 정수가 하나 이상 들어 있는 리스트 listval을 입력받아 그중 가장 작은 정수를 반환하는 "
                "함수 min_val(listval)을 작성하세요."),
    418: ("사전순 최대 리스트 찾기", None),
    420: (None, "음이 아닌 정수 n을 입력받아 처음 n개의 짝수 자연수(2, 4, ..., 2n)의 세제곱의 합을 정수로 반환하는 "
                "함수 cube_Sum(n)을 작성하세요. n이 0이면 0을 반환합니다."),
    443: (None, "비어 있지 않은 숫자 리스트 list1을 입력받아 가장 작은 원소를 반환하는 함수 largest_neg(list1)을 작성하세요."),
    566: (None, "0 이상의 정수 n(15자리 이하)을 입력받아 각 자릿수의 합을 정수로 반환하는 함수 sum_digits(n)을 작성하세요."),
    573: (None, "정수 리스트 list_data를 입력받아, 리스트에 나오는 서로 다른 값을 각각 한 번씩만 곱한 결과를 반환하는 "
                "함수 unique_product(list_data)를 작성하세요. 빈 리스트가 주어지면 1을 반환합니다."),
    612: (None, "모든 행의 길이가 같은 2차원 리스트 lst를 입력받아, 같은 인덱스의 원소끼리 묶어 행과 열을 바꾼(전치한) "
                "2차원 리스트를 반환하는 함수 merge(lst)를 작성하세요."),
    640: (None, "비어 있지 않은 문자열 리스트 items를 입력받아 첫 번째 문자열에서 내용이 있는 소괄호 쌍과 그 내용을 제거한 "
                "문자열을 반환하는 함수 remove_parenthesis(items)를 작성하세요. 여는 괄호 바로 앞에 공백이 있으면 한 칸도 함께 "
                "제거합니다. 괄호는 중첩되지 않습니다."),
    724: (None, "0 이상의 정수 base와 power를 입력받아, base의 power제곱을 십진수로 썼을 때 각 자릿수의 합을 정수로 반환하는 "
                "함수 power_base_sum(base, power)를 작성하세요."),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    n = 0
    for tid, (title, desc) in sorted(FIX.items()):
        f = pathlib.Path(a.folder) / f"{tid}.json"
        if not f.exists():
            print(f"없음: {f}")
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if desc and d["func"] not in desc:
            raise SystemExit(f"{tid}: 설명에 함수 이름 {d['func']}이 없음")
        if title:
            d["title"] = title
        if desc:
            d["description"] = desc
        if not a.dry_run:
            f.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        n += 1
        print(f"{tid:>4} {d['title']}")
    print(f"\n고침 {n}개" + (" (건식, 파일 안 바꿈)" if a.dry_run else ""))


if __name__ == "__main__":
    main()
