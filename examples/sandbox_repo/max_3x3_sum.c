/*
 * 最大 3x3 子矩阵和
 * 给定一个 rows x cols 的矩形，每个格子有一个整数，
 * 用 3x3 的方框框选数字，求可能的最大和。
 *
 * 思路：暴力滑动窗口 O(rows * cols * 9)，由于 3x3 很小，直接计算。
 * 若追求更快，可先做前缀和优化到 O(rows * cols)，但本题无需。
 */

#include <stdio.h>
#include <limits.h>

/* 计算矩阵中所有 3x3 子矩阵的最大和 */
int max_3x3_sum(const int *matrix, int rows, int cols)
{
    if (rows < 3 || cols < 3)
        return INT_MIN;  /* 无法放置 3x3 方框 */

    int max_sum = INT_MIN;

    for (int i = 0; i <= rows - 3; i++)
    {
        for (int j = 0; j <= cols - 3; j++)
        {
            int sum = 0;
            for (int di = 0; di < 3; di++)
                for (int dj = 0; dj < 3; dj++)
                    sum += matrix[(i + di) * cols + (j + dj)];

            if (sum > max_sum)
                max_sum = sum;
        }
    }

    return max_sum;
}

/* ----- 测试（main） ----- */
int main(void)
{
    /* 示例：4x5 矩阵 */
    int matrix[4][5] = {
        { 1,  2,  3,  4,  5},
        { 6,  7,  8,  9, 10},
        {11, 12, 13, 14, 15},
        {16, 17, 18, 19, 20}
    };

    int rows = 4, cols = 5;
    int result = max_3x3_sum((const int *)matrix, rows, cols);

    printf("最大 3x3 子矩阵和 = %d\n", result);

    /* 预期：
     * 左上角 (1,1) 的 3x3 覆盖：
     *  7+8+9 + 12+13+14 + 17+18+19 = 7+8+9+12+13+14+17+18+19 = 117
     * 左上角 (0,0) 的 3x3 覆盖：
     *  1+2+3+6+7+8+11+12+13 = 63
     * 左上角 (0,1) 的 3x3 覆盖：
     *  2+3+4+7+8+9+12+13+14 = 72
     * 左上角 (0,2) 的 3x3 覆盖：
     *  3+4+5+8+9+10+13+14+15 = 81
     * 左上角 (1,0) 的 3x3 覆盖：
     *  6+7+8+11+12+13+16+17+18 = 108
     * 左上角 (1,1) 的 3x3 覆盖：
     *  7+8+9+12+13+14+17+18+19 = 117
     * 左上角 (1,2) 的 3x3 覆盖：
     *  8+9+10+13+14+15+18+19+20 = 126  ← 最大
     */

    return 0;
}