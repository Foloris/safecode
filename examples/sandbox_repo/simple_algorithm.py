"""简单算法：二分查找（Binary Search）"""


def binary_search(arr: list[int], target: int) -> int:
    """
    在有序数组 arr 中查找 target。
    返回目标值的索引，若不存在则返回 -1。
    """
    left, right = 0, len(arr) - 1

    while left <= right:
        mid = (left + right) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1

    return -1


def main():
    data = [1, 3, 5, 7, 9, 11, 13, 15]
    tests = [7, 2, 15, 0]

    for t in tests:
        idx = binary_search(data, t)
        print(f"查找 {t:2d} → 索引 {idx}")


if __name__ == "__main__":
    main()