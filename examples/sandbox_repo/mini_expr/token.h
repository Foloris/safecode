#ifndef TOKEN_H
#define TOKEN_H

typedef enum {
    /* Literals & identifiers */
    TOK_INTEGER,
    TOK_IDENTIFIER,
    /* Arithmetic */
    TOK_PLUS, TOK_MINUS, TOK_STAR, TOK_SLASH, TOK_PERCENT,
    /* Comparison */
    TOK_EQ, TOK_NE, TOK_LT, TOK_LE, TOK_GT, TOK_GE,
    /* Logical */
    TOK_AND, TOK_OR, TOK_NOT,
    /* Assignment */
    TOK_ASSIGN,
    /* Delimiters */
    TOK_LPAREN, TOK_RPAREN,
    TOK_LBRACE, TOK_RBRACE,
    TOK_SEMICOLON,
    /* Keywords */
    TOK_IF, TOK_ELSE, TOK_WHILE,
    TOK_PRINT, TOK_ABS,
    /* Special */
    TOK_EOF,
    TOK_ERROR
} TokenKind;

typedef struct {
    TokenKind kind;
    int int_val;       /* for TOK_INTEGER */
    char *str_val;     /* for TOK_IDENTIFIER, owned by lexer */
    int line, col;
} Token;

#endif /* TOKEN_H */