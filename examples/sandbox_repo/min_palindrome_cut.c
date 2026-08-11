/*
 * 最少回文字符串分割算法
 * 给定字符串，求最少切割次数，使得每一段都是回文串
 * 时间复杂度 O(n²)，空间复杂度 O(n²)
 */

#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <stdlib.h>
#include <limits.h>

// 计算最少切割次数，并将切割位置存入 cuts_pos（动态分配）
// 返回切割次数，-1 表示错误
int min_cut(const char *s, int **cuts_pos, int *cut_count) {
    int n = strlen(s);
    if (n == 0) {
        *cuts_pos = NULL;
        *cut_count = 0;
        return 0;
    }

    // pal[i][j] = true 表示 s[i..j] 是回文
    bool **pal = (bool **)malloc(n * sizeof(bool *));
    for (int i = 0; i < n; i++) {
        pal[i] = (bool *)calloc(n, sizeof(bool));
        pal[i][i] = true; // 单个字符是回文
    }

    // 用 DP 计算所有子串是否回文
    for (int len = 2; len <= n; len++) {
        for (int i = 0; i + len - 1 < n; i++) {
            int j = i + len - 1;
            if (s[i] == s[j]) {
                if (len == 2)
                    pal[i][j] = true;
                else
                    pal[i][j] = pal[i + 1][j - 1];
            } else {
                pal[i][j] = false;
            }
        }
    }

    // cut[i] = 前缀 s[0..i] 的最少切割次数
    int *cut = (int *)malloc(n * sizeof(int));
    // split[i] = 切割位置（最后一个切割点）
    int *split = (int *)malloc(n * sizeof(int));
    for (int i = 0; i < n; i++) {
        cut[i] = INT_MAX;
        if (pal[0][i]) {
            cut[i] = 0;
            split[i] = -1; // 无需切割
        } else {
            for (int j = 0; j < i; j++) {
                if (pal[j + 1][i] && cut[j] != INT_MAX && cut[j] + 1 < cut[i]) {
                    cut[i] = cut[j] + 1;
                    split[i] = j;
                }
            }
        }
    }

    int result = cut[n - 1];

    // 回溯切割位置
    int *tmp = (int *)malloc(n * sizeof(int));
    int cnt = 0;
    int pos = n - 1;
    while (pos >= 0 && split[pos] != -1) {
        tmp[cnt++] = split[pos];
        pos = split[pos];
    }
    // 反转为从左到右的顺序
    *cuts_pos = (int *)malloc(cnt * sizeof(int));
    for (int i = 0; i < cnt; i++) {
        (*cuts_pos)[i] = tmp[cnt - 1 - i];
    }
    *cut_count = cnt;

    // 释放内存
    free(tmp);
    free(split);
    free(cut);
    for (int i = 0; i < n; i++) free(pal[i]);
    free(pal);

    return result;
}

// 打印分割结果
void print_partition(const char *s) {
    int n = strlen(s);
    if (n == 0) {
        printf("空字符串\n");
        return;
    }

    int *cuts_pos = NULL;
    int cut_count = 0;
    int cuts = min_cut(s, &cuts_pos, &cut_count);

    printf("字符串: \"%s\"\n", s);
    printf("最少切割次数: %d\n", cuts);
    printf("分割结果: ");

    int start = 0;
    for (int i = 0; i < cut_count; i++) {
        // 输出 s[start .. cuts_pos[i]]
        for (int j = start; j <= cuts_pos[i]; j++)
            putchar(s[j]);
        printf(" | ");
        start = cuts_pos[i] + 1;
    }
    // 最后一段
    for (int j = start; j < n; j++)
        putchar(s[j]);
    printf("\n\n");

    free(cuts_pos);
}

int main() {
    // 测试用例
    const char *tests[] = {
        "aab",
        "a",
        "ab",
        "aaab",
        "abacdc",
        "racecar",
        "abcba",
        "abccba",
        "banana",
        "abcdefg",
        "noonabbad",
        ""
    };
    int num_tests = sizeof(tests) / sizeof(tests[0]);

    for (int i = 0; i < num_tests; i++) {
        print_partition(tests[i]);
    }

    return 0;
}