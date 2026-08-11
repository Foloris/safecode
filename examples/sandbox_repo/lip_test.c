#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include "lip.h"

static void run_test(const char* name, const int* matrix, int m, int n, int expected) {
    int result = longest_increasing_path(matrix, m, n);
    printf("Test %s: got %d, expected %d\n", name, result, expected);
    if (result != expected) {
        printf("FAILED\n");
        exit(1);
    }
}

int main(void) {
    // a) LeetCode example
    {
        int m = 3, n = 3;
        int matrix[] = {9,9,4, 6,6,8, 2,1,1};
        run_test("a) 3x3 LeetCode", matrix, m, n, 4);
    }
    // b) Another 3x3
    {
        int m = 3, n = 3;
        int matrix[] = {3,4,5, 3,2,6, 2,2,1};
        run_test("b) 3x3 path 3-4-5-6", matrix, m, n, 4);
    }
    // c) Single element
    {
        int m = 1, n = 1;
        int matrix[] = {7};
        run_test("c) single element", matrix, m, n, 1);
    }
    // d) All equal values -> no strict increase -> path length = 1
    {
        int m = 3, n = 3;
        int matrix[] = {5,5,5, 5,5,5, 5,5,5};
        run_test("d) all equal 3x3", matrix, m, n, 1);
    }
    // e) All same values
    {
        int m = 2, n = 2;
        int matrix[] = {5,5, 5,5};
        run_test("e) all same 2x2", matrix, m, n, 1);
    }
    // f) Single row increasing
    {
        int m = 1, n = 5;
        int matrix[] = {1,2,3,4,5};
        run_test("f) single row increasing", matrix, m, n, 5);
    }
    // g) 2x2 small spiral
    {
        int m = 2, n = 2;
        int matrix[] = {1,2, 4,3};
        // 1->2->3->4  length 4
        run_test("g) 2x2 spiral", matrix, m, n, 4);
    }
    // h) Strictly decreasing 3x3 — path from 1 to 9
    {
        int m = 3, n = 3;
        int matrix[] = {9,8,7, 6,5,4, 3,2,1};
        // Longest increasing path: 1->2->3->6->9 (length 5) or 1->4->7->8->9 etc.
        run_test("h) strictly decreasing", matrix, m, n, 5);
    }
    printf("All tests passed!\n");
    return 0;
}