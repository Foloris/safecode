/*
 * 算法二：暴力法 O(n²)
 * 最大子数组和问题（Maximum Subarray Problem）
 *
 * 思路：固定左端点 l，向右扩展右端点 r 时累加求和，
 * 避免最内层循环。每次 r 右移，只需将 nums[r] 加到
 * 当前和上，即可得到子数组 nums[l..r] 的和。
 *
 * 时间复杂度：O(n²)
 * 空间复杂度：O(1)
 */

#include <stdio.h>
#include <limits.h>

int max_subarray_brute_force_quadratic(const int *nums, int n,
                                        int *out_l, int *out_r) {
    int max_sum = INT_MIN;
    int best_l = 0, best_r = 0;

    for (int l = 0; l < n; l++) {
        int sum = 0;
        for (int r = l; r < n; r++) {
            sum += nums[r];   // 累加，复用之前的结果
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