#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "token.h"
#include "lexer.h"
#include "ast.h"
#include "parser.h"
#include "eval.h"

static void run_code(const char *src) {
    Lexer *lex = lexer_new(src);
    Parser *parser = parser_new(lex);
    ASTNode *prog = parse_program(parser);
    Env *env = env_new();
    eval_node(env, prog);
    ast_free(prog);
    env_free(env);
    parser_free(parser);
    lexer_free(lex);
}

int main(int argc, char *argv[]) {
    if (argc == 1) {
        fprintf(stderr, "Usage: mini_expr -e \"code\" | file.mx\n");
        return 1;
    }
    if (argc >= 3 && strcmp(argv[1], "-e") == 0) {
        run_code(argv[2]);
        return 0;
    }
    /* Read file */
    const char *path = argv[1];
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "Error: cannot open file '%s'\n", path);
        return 1;
    }
    fseek(f, 0, SEEK_END);
    long len = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *buf = malloc(len + 1);
    fread(buf, 1, len, f);
    fclose(f);
    buf[len] = '\0';
    run_code(buf);
    free(buf);
    return 0;
}