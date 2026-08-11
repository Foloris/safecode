#ifndef EVAL_H
#define EVAL_H

#include "ast.h"

typedef struct Env Env;

Env *env_new(void);
void env_free(Env *env);
int env_get(Env *env, const char *name, int *out);
void env_set(Env *env, const char *name, int val);

int eval_node(Env *env, ASTNode *node);

#endif /* EVAL_H */