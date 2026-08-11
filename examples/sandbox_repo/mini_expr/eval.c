#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "eval.h"
#include "ast.h"
#include "token.h"

/* Environment: simple linked list of variable bindings */
typedef struct EnvEntry {
    char *name;
    int val;
    struct EnvEntry *next;
} EnvEntry;

struct Env {
    EnvEntry *head;
};

Env *env_new(void) {
    Env *env = calloc(1, sizeof(Env));
    return env;
}

void env_free(Env *env) {
    EnvEntry *e = env->head;
    while (e) {
        EnvEntry *next = e->next;
        free(e->name);
        free(e);
        e = next;
    }
    free(env);
}

int env_get(Env *env, const char *name, int *out) {
    EnvEntry *e = env->head;
    while (e) {
        if (strcmp(e->name, name) == 0) {
            *out = e->val;
            return 1;
        }
        e = e->next;
    }
    return 0;
}

void env_set(Env *env, const char *name, int val) {
    EnvEntry *e = env->head;
    while (e) {
        if (strcmp(e->name, name) == 0) {
            e->val = val;
            return;
        }
        e = e->next;
    }
    /* Not found - create new */
    EnvEntry *new_e = malloc(sizeof(EnvEntry));
    new_e->name = strdup(name);
    new_e->val = val;
    new_e->next = env->head;
    env->head = new_e;
}

/* Forward declaration for recursion */
static int eval_internal(Env *env, ASTNode *node, int *had_error);

/* Helper: evaluate a node and return its value. Prints error and exits on error. */
static int eval_safe(Env *env, ASTNode *node) {
    int err = 0;
    int val = eval_internal(env, node, &err);
    if (err) {
        exit(1);
    }
    return val;
}

static int eval_internal(Env *env, ASTNode *node, int *had_error) {
    if (!node) return 0;
    switch (node->kind) {
        case NODE_INTEGER:
            return node->int_val;

        case NODE_IDENTIFIER: {
            int val;
            if (!env_get(env, node->name, &val)) {
                fprintf(stderr, "Runtime error: undefined variable '%s' at %d:%d\n",
                        node->name, node->token.line, node->token.col);
                *had_error = 1;
                return 0;
            }
            return val;
        }

        case NODE_BINOP: {
            int left = eval_safe(env, node->left);
            /* Short-circuit for && and || */
            if (node->token.kind == TOK_AND) {
                if (!left) return 0; /* short-circuit */
                int right = eval_safe(env, node->right);
                return right ? 1 : 0;
            }
            if (node->token.kind == TOK_OR) {
                if (left) return 1; /* short-circuit */
                int right = eval_safe(env, node->right);
                return right ? 1 : 0;
            }

            int right = eval_safe(env, node->right);
            switch (node->token.kind) {
                case TOK_PLUS: return left + right;
                case TOK_MINUS: return left - right;
                case TOK_STAR: return left * right;
                case TOK_SLASH:
                    if (right == 0) {
                        fprintf(stderr, "Runtime error: division by zero at %d:%d\n",
                                node->token.line, node->token.col);
                        *had_error = 1;
                        return 0;
                    }
                    return left / right;
                case TOK_PERCENT:
                    if (right == 0) {
                        fprintf(stderr, "Runtime error: division by zero (mod) at %d:%d\n",
                                node->token.line, node->token.col);
                        *had_error = 1;
                        return 0;
                    }
                    return left % right;
                case TOK_EQ: return left == right ? 1 : 0;
                case TOK_NE: return left != right ? 1 : 0;
                case TOK_LT: return left < right ? 1 : 0;
                case TOK_LE: return left <= right ? 1 : 0;
                case TOK_GT: return left > right ? 1 : 0;
                case TOK_GE: return left >= right ? 1 : 0;
                default:
                    fprintf(stderr, "Internal error: unknown binop kind %d\n", node->token.kind);
                    *had_error = 1;
                    return 0;
            }
        }

        case NODE_UNARY: {
            int val = eval_safe(env, node->left);
            if (node->int_val == 1) /* NOT */
                return val ? 0 : 1;
            else /* NEG */
                return -val;
        }

        case NODE_ASSIGN: {
            int val = eval_safe(env, node->right);
            env_set(env, node->name, val);
            return val;
        }

        case NODE_PRINT: {
            int val = eval_safe(env, node->left);
            printf("%d\n", val);
            return val;
        }

        case NODE_ABS: {
            int val = eval_safe(env, node->left);
            return val < 0 ? -val : val;
        }

        case NODE_STMT_LIST: {
            int result = 0;
            ASTNode *cur = node->left;
            while (cur) {
                result = eval_safe(env, cur);
                cur = cur->next;
            }
            return result;
        }

        case NODE_IF: {
            int cond = eval_safe(env, node->cond);
            if (cond) {
                return eval_safe(env, node->then_body);
            } else if (node->else_body) {
                return eval_safe(env, node->else_body);
            }
            return 0;
        }

        case NODE_WHILE: {
            int result = 0;
            while (1) {
                int cond = eval_safe(env, node->cond);
                if (!cond) break;
                result = eval_safe(env, node->then_body);
            }
            return result;
        }

        case NODE_EMPTY:
            return 0;

        default:
            fprintf(stderr, "Internal error: unknown node kind %d\n", node->kind);
            *had_error = 1;
            return 0;
    }
}

/* Public interface */
int eval_node(Env *env, ASTNode *node) {
    return eval_safe(env, node);
}