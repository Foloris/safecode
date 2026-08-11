#ifndef PARSER_H
#define PARSER_H

#include "token.h"
#include "lexer.h"
#include "ast.h"

typedef struct Parser Parser;

Parser *parser_new(Lexer *lex);
ASTNode *parse_program(Parser *p);
void parser_free(Parser *p);

#endif /* PARSER_H */