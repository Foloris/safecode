/*
 * 最大子数组和问题（Maximum Subarray Problem）—— 多种算法实现
 *
 * 给定一个整数数组 nums（长度为 n），寻找一个连续子数组 nums[l..r]
 * （0 ≤ l ≤ r < n，至少包含一个元素），使得该子数组内所有元素的和最大化。
 *
 * 算法：
 *   1. 暴力法 O(n³) —— 枚举所有子数组
 *   2. 暴力法 O(n²) —— 优化枚举
 *   3. 分治法 O(n log n)
 *   4. Kadane 算法 O(n) —— DP
 *   5. 前缀和 O(n)   —— 贪心
 */

#include <stdio.h>
#include <stdlib.h>
#include <limits.h>
#include <string.h>
#include <time.h>

/* ================================================================
 * 1. 暴力法 O(n³) —— 三重循环枚举所有子数组
 * ================================================================ */
int max_subarray_brute_force_cubic(const int *nums, int n, 
                                    int *out_l, int *out_r) {
    int max_sum = INT_MIN;
    int best_l = 0, best_r = 0;

    for (int l = 0; l < n; l++) {
        for (int r = l; r < n; r++) {
            int sum = 0;
            for (int k = l; k <= r; k++) {
                sum += nums[k];
            }
            if (sum > max_sum) {
                max_sum = sum;
                best_l = l;
                best_r = r;
            }
        }
    }

    *out_l = best_l;
    *out_r = best_r;
    return max_sum;
}

/* ================================================================
 * 2. 暴力法 O(n²) —— 优化，固定左端点，累加右端点
 * ================================================================ */
int max_subarray_brute_force_quadratic(const int *nums, int n,
                                        int *out_l, int *out_r) {
    int max_sum = INT_MIN;
    int best_l = 0, best_r = 0;

    for (int l = 0; l < n; l++) {
        int sum = 0;
        for (int r = l; r < n; r++) {
            sum += nums[r];   // 累加，避免内层循环
            if (sum > max_sum) {
                max_sum = sum;
                best_l = l;
                best_r = r;
            }
        }
    }

    *out_l = best_l;
    *out_r = best_r;
    return max_sum;
}

/* ================================================================
 * 3. 分治法 O(n log n)
 * ================================================================ */

/* 辅助：跨过中点的最大子数组 */
static int cross_max_subarray(const int *nums, int l, int mid, int r,
                               int *out_l, int *out_r) {
    int left_sum = INT_MIN;
    int sum = 0;
    int best_left = mid;
    for (int i = mid; i >= l; i--) {
        sum += nums[i];
        if (sum > left_sum) {
            left_sum = sum;
            best_left = i;
        }
    }

    int right_sum = INT_MIN;
    sum = 0;
    int best_right = mid + 1;
    for (int i = mid + 1; i <= r; i++) {
        sum += nums[i];
        if (sum > right_sum) {
            right_sum = sum;
            best_right = i;
        }
    }

    *out_l = best_left;
    *out_r = best_right;
    return left_sum + right_sum;
}

/* 递归分治 */
static int divide_and_conquer(const int *nums, int l, int r,
                               int *out_l, int *out_r) {
    if (l == r) {
        *out_l = l;
        *out_r = r;
        return nums[l];
    }

    int mid = l + (r - l) / 2;

    int left_l, left_r, right_l, right_r, cross_l, cross_r;
    int left_sum  = divide_and_conquer(nums, l, mid, &left_l, &left_r);
    int right_sum = divide_and_conquer(nums, mid + 1, r, &right_l, &right_r);
    int cross_sum = cross_max_subarray(nums, l, mid, r, &cross_l, &cross_r);

    if (left_sum >= right_sum && left_sum >= cross_sum) {
        *out_l = left_l;
        *out_r = left_r;
        return left_sum;
    } else if (right_sum >= left_sum && right_sum >= cross_sum) {
        *out_l = right_l;
        *out_r = right_r;
        return right_sum;
    } else {
        *out_l = cross_l;
        *out_r = cross_r;
        return cross_sum;
    }
}

int max_subarray_divide_conquer(const int *nums, int n,
                                 int *out_l, int *out_r) {
    return divide_and_conquer(nums, 0, n - 1, out_l, out_r);
}


/* ================================================================
 * 4. Kadane 算法 O(n) —— 动态规划
 *  dp[i] = max(nums[i], dp[i-1] + nums[i])
 * ================================================================ */
int max_subarray_kadane(const int *nums, int n, int *out_l, int *out_r) {
    if (n <= 0) return 0;

    int max_sum = nums[0];
    int cur_sum = nums[0];
    int best_l = 0, best_r = 0;
    int tmp_l = 0;  // 当前子数组的左端点

    for (int i = 1; i < n; i++) {
        // 如果当前和小于0，则重新开始
        if (cur_sum < 0) {
            cur_sum = nums[i];
            tmp_l = i;
        } else {
            cur_sum += nums[i];
        }

        if (cur_sum > max_sum) {
            max_sum = cur_sum;
            best_l = tmp_l;
            best_r = i;
        }
    }

    *out_l = best_l;
    *out_r = best_r;
    return max_sum;
}

/* ================================================================
 * 5. 前缀和法 O(n) —— 记录最小前缀和
 *  max_sum = max(prefix[i] - min_prefix_before_i)
 * ================================================================ */
int max_subarray_prefix_sum(const int *nums, int n, int *out_l, int *out_r) {
    if (n <= 0) return 0;

    // prefix[i] = nums[0] + ... + nums[i]
    int *prefix = (int *)malloc(n * sizeof(int));
    prefix[0] = nums[0];
    for (int i = 1; i < n; i++) {
        prefix[i] = prefix[i - 1] + nums[i];
    }

    int max_sum = prefix[0];
    int best_l = 0, best_r = 0;
    int min_prefix = 0;       // 最小前缀和（初始为0，表示空前缀）
    int min_prefix_idx = -1;  // 空前缀的索引为 -1

    for (int i = 0; i < n; i++) {
        // 当前子数组和 = prefix[i] - min_prefix
        if (prefix[i] - min_prefix > max_sum) {
            max_sum = prefix[i] - min_prefix;
            best_l = min_prefix_idx + 1;
            best_r = i;
        }

        // 更新最小前缀和（注意：是在处理完当前 i 之后更新）
        // 这样 min_prefix 始终是 i 之前的最小前缀
        if (i == 0 || prefix[i] < min_prefix) {
            // 但是这里有个问题：对于 i=0，min_prefix 应该是 0（空前缀）
            // 所以我们需要在循环开始时用 prefix[i] 减去的是之前的最小前缀
            // 正确的做法是：先在循环开始时计算，再更新最小前缀
        }
    }

    // 修正：重新实现更清晰的逻辑
    // 其实上面的逻辑有 bug，用更清晰的方式重写
    free(prefix);

    // 重新实现
    max_sum = nums[0];
    best_l = 0;
    best_r = 0;
    min_prefix = 0;
    min_prefix_idx = -1;

    // 重新计算前缀和并同时处理
    int cur_prefix = 0;
    for (int i = 0; i < n; i++) {
        cur_prefix += nums[i];
        if (cur_prefix - min_prefix > max_sum) {
            max_sum = cur_prefix - min_prefix;
            best_l = min_prefix_idx + 1;
            best_r = i;
        }
        if (cur_prefix < min_prefix) {
            min_prefix = cur_prefix;
            min_prefix_idx = i;
        }
    }

    *out_l = best_l;
    *out_r = best_r;
    return max_sum;
}


/* ================================================================
 * 辅助：打印数组和结果
 * ================================================================ */
void print_array(const int *nums, int n) {
    printf("[");
    for (int i = 0; i < n; i++) {
        printf("%d", nums[i]);
        if (i < n - 1) printf(", ");
    }
    printf("]");
}

void print_result(const char *algo_name, const int *nums, int n,
                  int sum, int l, int r) {
    printf("%-30s  sum=%4d  区间=[%d, %d]  子数组=[", algo_name, sum, l, r);
    for (int i = l; i <= r; i++) {
        printf("%d", nums[i]);
        if (i < r) printf(", ");
    }
    printf("]\n");
}

/* ================================================================
 * 测试
 * ================================================================ */
void test_case(const int *nums, int n, const char *label) {
    printf("\n========== 测试: %s\n", label);
    printf("数组: ");
    print_array(nums, n);
    printf("\n\n");

    int l, r, sum;

    /* 1. O(n³) 暴力 */
    sum = max_subarray_brute_force_cubic(nums, n, &l, &r);
    print_result("1. 暴力法 O(n³)", nums, n, sum, l, r);

    /* 2. O(n²) 暴力 */
    sum = max_subarray_brute_force_quadratic(nums, n, &l, &r);
    print_result("2. 暴力法 O(n²)", nums, n, sum, l, r);

    /* 3. 分治 */
    sum = max_subarray_divide_conquer(nums, n, &l, &r);
    print_result("3. 分治法 O(n log n)", nums, n, sum, l, r);

    /* 4. Kadane */
    sum = max_subarray_kadane(nums, n, &l, &r);
    print_result("4. Kadane 算法 O(n)", nums, n, sum, l, r);

    /* 5. 前缀和 */
    sum = max_subarray_prefix_sum(nums, n, &l, &r);
    print_result("5. 前缀和法 O(n)", nums, n, sum, l, r);
}

int main() {
    /* 测试用例 1: LeetCode 经典示例 */
    int arr1[] = {-2, 1, -3, 4, -1, 2, 1, -5, 4};
    test_case(arr1, sizeof(arr1) / sizeof(arr1[0]), "经典示例");

    /* 测试用例 2: 全负数 */
    int arr2[] = {-5, -3, -8, -1, -7};
    test_case(arr2, sizeof(arr2) / sizeof(arr2[0]), "全负数");

    /* 测试用例 3: 全正数 */
    int arr3[] = {1, 2, 3, 4, 5};
    test_case(arr3, sizeof(arr3) / sizeof(arr3[0]), "全正数");

    /* 测试用例 4: 单个元素 */
    int arr4[] = {42};
    test_case(arr4, sizeof(arr4) / sizeof(arr4[0]), "单个元素");

    /* 测试用例 5: 两个元素 */
    int arr5[] = {-2, 1};
    test_case(arr5, sizeof(arr5) / sizeof(arr5[0]), "两个元素");

    /* 测试用例 6: 交替正负 */
    int arr6[] = {1, -1, 1, -1, 1, -1, 1};
    test_case(arr6, sizeof(arr6) / sizeof(arr6[0]), "交替正负");

    /* 测试用例 7: 大负数在中间 */
    int arr7[] = {10, -100, 10, 20, 30, -200, 5};
    test_case(arr7, sizeof(arr7) / sizeof(arr7[0]), "大负数在中间");

    /* 测试用例 8: 随机大数组（性能测试） */
    srand(42);
    int n = 10000;
    int *arr8 = (int *)malloc(n * sizeof(int));
    for (int i = 0; i < n; i++) {
        arr8[i] = (rand() % 2001) - 1000;  // -1000 ~ 1000
    }

    printf("\n========== 性能测试 (n = %d)\n", n);
    clock_t start, end;
    double time_kadane, time_prefix, time_dc, time_quad, time_cubic;

    int l, r, sum_k, sum_p, sum_dc, sum_q, sum_c;

    /* 只对 O(n) 和 O(n log n) 算法做性能测试，O(n²) 和 O(n³) 跳过 */
    start = clock();
    sum_k = max_subarray_kadane(arr8, n, &l, &r);
    end = clock();
    time_kadane = (double)(end - start) / CLOCKS_PER_SEC;
    printf("Kadane O(n):     sum=%d  耗时=%.6f s\n", sum_k, time_kadane);

    start = clock();
    sum_p = max_subarray_prefix_sum(arr8, n, &l, &r);
    end = clock();
    time_prefix = (double)(end - start) / CLOCKS_PER_SEC;
    printf("前缀和 O(n):     sum=%d  耗时=%.6f s\n", sum_p, time_prefix);

    start = clock();
    sum_dc = max_subarray_divide_conquer(arr8, n, &l, &r);
    end = clock();
    time_dc = (double)(end - start) / CLOCKS_PER_SEC;
    printf("分治 O(n log n): sum=%d  耗时=%.6f s\n", sum_dc, time_dc);

    /* 小规模验证正确性 */
    printf("\n验证正确性: Kadane vs 分治 vs 前缀和: ");
    printf("%s\n", (sum_k == sum_p && sum_p == sum_dc) ? "一致 ✓" : "不一致 ✗");

    free(arr8);
    return 0;
}