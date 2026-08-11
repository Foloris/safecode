/**
 * alu_enhanced.c — 建议的 ALU 实现
 * 
 * 功能：
 *   - 8 种基本算术 / 逻辑运算
 *   - 4 个状态标志：零(Z)、进位(C)、溢出(V)、负数(N)
 *   - 使用 uint32_t 保证跨平台一致性
 *   - 清晰的枚举命名 + 注释
 */

#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>

/* ========== 操作码枚举 ========== */
typedef enum {
    ALU_ADD,   // 加法
    ALU_SUB,   // 减法
    ALU_AND,   // 按位与
    ALU_OR,    // 按位或
    ALU_XOR,   // 按位异或
    ALU_NOT,   // 按位取反 (操作数 a)
    ALU_SHL,   // 逻辑左移 (a << b)
    ALU_SHR    // 逻辑右移 (a >> b)
} alu_op_t;

/* ========== 状态标志结构 ========== */
typedef struct {
    bool zero;      // 结果为零
    bool carry;     // 进位 / 借位
    bool overflow;  // 有符号溢出
    bool negative;  // 结果为负 (最高位为 1)
} alu_flags_t;

/* ========== ALU 结果结构 ========== */
typedef struct {
    uint32_t    value;
    alu_flags_t flags;
} alu_result_t;

/* ========== 核心 ALU 函数 ========== */
alu_result_t alu(uint32_t a, uint32_t b, alu_op_t op) {
    alu_result_t res = {0, {false, false, false, false}};

    switch (op) {
        case ALU_ADD: {
            uint64_t sum = (uint64_t)a + b;
            res.value = (uint32_t)sum;
            res.flags.carry    = (sum >> 32) != 0;
            /* 有符号溢出：正+正=负 或 负+负=正 */
            res.flags.overflow = ((a >> 31) == (b >> 31)) &&
                                 ((res.value >> 31) != (a >> 31));
            break;
        }
        case ALU_SUB: {
            uint64_t diff = (uint64_t)a - b;
            res.value = (uint32_t)diff;
            res.flags.carry    = (diff >> 32) != 0;   // 借位
            /* 有符号溢出：正-负=负 或 负-正=正 */
            res.flags.overflow = ((a >> 31) != (b >> 31)) &&
                                 ((res.value >> 31) != (a >> 31));
            break;
        }
        case ALU_AND:
            res.value = a & b;
            break;
        case ALU_OR:
            res.value = a | b;
            break;
        case ALU_XOR:
            res.value = a ^ b;
            break;
        case ALU_NOT:
            res.value = ~a;
            break;
        case ALU_SHL: {
            /* 只取低 5 位作为移位量，避免 undefined behavior */
            uint32_t shift = b & 0x1F;
            res.value = a << shift;
            /* 如果移出位非零，进位标志置位 */
            if (shift > 0) {
                res.flags.carry = (a >> (32 - shift)) != 0;
            }
            break;
        }
        case ALU_SHR: {
            uint32_t shift = b & 0x1F;
            res.value = a >> shift;
            if (shift > 0) {
                res.flags.carry = (a & ((1u << shift) - 1)) != 0;
            }
            break;
        }
        default:
            printf("警告：不支持的 ALU 操作码 %d\n", op);
            break;
    }

    /* 通用标志：零 & 负 */
    res.flags.zero     = (res.value == 0);
    res.flags.negative = (res.value >> 31) != 0;

    return res;
}

/* ========== 辅助打印 ========== */
void print_result(const char *label, alu_result_t r) {
    printf("%-8s => 0x%08X  Z=%d C=%d V=%d N=%d\n",
           label, r.value,
           r.flags.zero, r.flags.carry,
           r.flags.overflow, r.flags.negative);
}

/* ========== 测试主函数 ========== */
int main(void) {
    uint32_t a = 0x0F, b = 0x03;

    printf("测试 ALU (a = 0x%08X, b = 0x%08X)\n", a, b);
    printf("----------------------------------------\n");
    print_result("ADD", alu(a, b, ALU_ADD));
    print_result("SUB", alu(a, b, ALU_SUB));
    print_result("AND", alu(a, b, ALU_AND));
    print_result("OR",  alu(a, b, ALU_OR));
    print_result("XOR", alu(a, b, ALU_XOR));
    print_result("NOT", alu(a, b, ALU_NOT));
    print_result("SHL", alu(a, b, ALU_SHL));
    print_result("SHR", alu(a, b, ALU_SHR));

    /* 额外测试：溢出与进位 */
    printf("\n--- 溢出 / 进位测试 ---\n");
    a = 0x7FFFFFFF; b = 1;
    print_result("ADD(ovf)", alu(a, b, ALU_ADD));

    a = 0x80000000; b = 0xFFFFFFFF;
    print_result("SUB(borrow)", alu(a, b, ALU_SUB));

    a = 0xFFFFFFFF; b = 0x1F;
    print_result("SHL(carry)", alu(a, b, ALU_SHL));

    return 0;
}