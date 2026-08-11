#ifndef AST_H
#define AST_H

#include "token.h"

typedef enum {
    NODE_INTEGER,
    NODE_IDENTIFIER,
    NODE_BINOP,   /* binary operator */
    NODE_UNARY,   /* unary ! - */
    NODE_ASSIGN,
    NODE_STMT_LIST,  /* sequence of statements */
    NODE_IF,
    NODE_WHILE,
    NODE_PRINT,
    NODE_ABS,
    NODE_EMPTY
} NodeKind;

typedef struct ASTNode {
    NodeKind kind;
    Token token;   /* for location info */
    int int_val;   /* for NODE_INTEGER */
    char *name;    /* for NODE_IDENTIFIER, NODE_ASSIGN LHS */
    struct ASTNode *left;
    struct ASTNode *right;   /* for NODE_BINOP, also used for RHS of assign */
    struct ASTNode *next;    /* for NODE_STMT_LIST chain */
    struct ASTNode *cond;    /* for NODE_IF, NODE_WHILE */
    struct ASTNode *then_body;
    struct ASTNode *else_body; /* for NODE_IF, NULL if no else */
} ASTNode;

ASTNode *ast_new_node(NodeKind kind);
void ast_free(ASTNode *node);

#endif /* AST_H */