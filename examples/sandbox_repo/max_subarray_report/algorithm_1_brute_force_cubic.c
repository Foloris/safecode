/*
 * 算法一：暴力法 O(n³)
 * 最大子数组和问题（Maximum Subarray Problem）
 *
 * 思路：枚举所有可能的子数组 nums[l..r]，
 * 对每个子数组求和，记录最大值。
 * 三重循环：l 从 0 到 n-1，r 从 l 到 n-1，k 从 l 到 r。
 *
 * 时间复杂度：O(n³)
 * 空间复杂度：O(1)
 */

#include <stdio.h>
#include <limits.h>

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