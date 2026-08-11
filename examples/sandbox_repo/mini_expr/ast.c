#include <stdlib.h>
#include <string.h>
#include "ast.h"

ASTNode *ast_new_node(NodeKind kind) {
    ASTNode *node = calloc(1, sizeof(ASTNode));
    if (!node) return NULL;
    node->kind = kind;
    return node;
}

void ast_free(ASTNode *node) {
    if (!node) return;
    if (node->name) free(node->name);
    ast_free(node->left);
    ast_free(node->right);
    ast_free(node->cond);
    ast_free(node->then_body);
    ast_free(node->else_body);
    free(node);
}