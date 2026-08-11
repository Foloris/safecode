#include <stdio.h>
#include <stdint.h>

typedef enum {
    ALU_ADD,
    ALU_SUB,
    ALU_AND,
    ALU_OR,
    ALU_XOR,
    ALU_NOT,
    ALU_SHL,
    ALU_SHR
} alu_op_t;

uint32_t alu(uint32_t a, uint32_t b, alu_op_t op) {
    switch (op) {
        case ALU_ADD: return a + b;
        case ALU_SUB: return a - b;
        case ALU_AND: return a & b;
        case ALU_OR:  return a | b;
        case ALU_XOR: return a ^ b;
        case ALU_NOT: return ~a;
        case ALU_SHL: return a << b;
        case ALU_SHR: return a >> b;
        default:
            printf("Unsupported ALU operation: %d\n", op);
            return 0;
    }
}

int main() {
    uint32_t a = 0x0F, b = 0x03;
    printf("a = 0x%X, b = 0x%X\n", a, b);
    printf("ADD: 0x%X\n", alu(a, b, ALU_ADD));
    printf("SUB: 0x%X\n", alu(a, b, ALU_SUB));
    printf("AND: 0x%X\n", alu(a, b, ALU_AND));
    printf("OR:  0x%X\n", alu(a, b, ALU_OR));
    printf("XOR: 0x%X\n", alu(a, b, ALU_XOR));
    printf("NOT: 0x%X\n", alu(a, b, ALU_NOT));
    printf("SHL: 0x%X\n", alu(a, b, ALU_SHL));
    printf("SHR: 0x%X\n", alu(a, b, ALU_SHR));
    return 0;
}