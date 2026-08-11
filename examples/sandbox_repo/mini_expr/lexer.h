#ifndef LEXER_H
#define LEXER_H

#include "token.h"

typedef struct Lexer Lexer;

Lexer *lexer_new(const char *src);
void lexer_free(Lexer *lex);
Token lexer_next_token(Lexer *lex);
Token lexer_peek_token(Lexer *lex);
void token_free(Token *t);

#endif /* LEXER_H */