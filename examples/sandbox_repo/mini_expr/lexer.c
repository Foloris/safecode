#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include "token.h"

/* Lexer state */
typedef struct {
    const char *src;
    int pos;
    int len;
    int line, col;
    Token *cur;  /* peek token */
    int has_peek;
} Lexer;

Lexer *lexer_new(const char *src) {
    Lexer *lex = calloc(1, sizeof(Lexer));
    lex->src = src;
    lex->len = (int)strlen(src);
    lex->pos = 0;
    lex->line = 1;
    lex->col = 1;
    lex->has_peek = 0;
    lex->cur = NULL;
    return lex;
}

void lexer_free(Lexer *lex) {
    if (lex->cur) {
        if (lex->cur->str_val) free(lex->cur->str_val);
        free(lex->cur);
    }
    free(lex);
}

static Token token_make(Lexer *lex, TokenKind kind) {
    Token t;
    t.kind = kind;
    t.int_val = 0;
    t.str_val = NULL;
    t.line = lex->line;
    t.col = lex->col;
    return t;
}

static void lexer_advance(Lexer *lex) {
    if (lex->pos < lex->len) {
        if (lex->src[lex->pos] == '\n') {
            lex->line++;
            lex->col = 1;
        } else {
            lex->col++;
        }
        lex->pos++;
    }
}

static char lexer_peek(Lexer *lex) {
    if (lex->pos >= lex->len) return '\0';
    return lex->src[lex->pos];
}

static char lexer_next(Lexer *lex) {
    char c = lexer_peek(lex);
    lexer_advance(lex);
    return c;
}

static void skip_whitespace(Lexer *lex) {
    while (lex->pos < lex->len) {
        char c = lex->src[lex->pos];
        if (c == ' ' || c == '\t' || c == '\n' || c == '\r')
            lexer_advance(lex);
        else
            break;
    }
}

/* Read a token into the provided Token pointer. Returns 1 on success, 0 on error. */
static int lexer_read_token(Lexer *lex, Token *t) {
    skip_whitespace(lex);
    if (lex->pos >= lex->len) {
        *t = token_make(lex, TOK_EOF);
        return 1;
    }
    char c = lexer_peek(lex);
    t->line = lex->line;
    t->col = lex->col;
    /* Identifier or keyword */
    if (isalpha(c) || c == '_') {
        int start = lex->pos;
        while (lex->pos < lex->len && (isalnum(lex->src[lex->pos]) || lex->src[lex->pos] == '_'))
            lexer_advance(lex);
        int len = lex->pos - start;
        char *word = malloc(len + 1);
        memcpy(word, lex->src + start, len);
        word[len] = '\0';
        t->str_val = word;
        if (strcmp(word, "if") == 0) { t->kind = TOK_IF; free(word); t->str_val = NULL; }
        else if (strcmp(word, "else") == 0) { t->kind = TOK_ELSE; free(word); t->str_val = NULL; }
        else if (strcmp(word, "while") == 0) { t->kind = TOK_WHILE; free(word); t->str_val = NULL; }
        else if (strcmp(word, "print") == 0) { t->kind = TOK_PRINT; free(word); t->str_val = NULL; }
        else if (strcmp(word, "abs") == 0) { t->kind = TOK_ABS; free(word); t->str_val = NULL; }
        else { t->kind = TOK_IDENTIFIER; }
        return 1;
    }
    /* Number */
    if (isdigit(c)) {
        int val = 0;
        while (lex->pos < lex->len && isdigit(lex->src[lex->pos])) {
            val = val * 10 + (lex->src[lex->pos] - '0');
            lexer_advance(lex);
        }
        t->kind = TOK_INTEGER;
        t->int_val = val;
        return 1;
    }
    /* Operators and delimiters */
    char c2 = (lex->pos + 1 < lex->len) ? lex->src[lex->pos + 1] : '\0';
    switch (c) {
        case '+': lexer_advance(lex); *t = token_make(lex, TOK_PLUS); return 1;
        case '-': lexer_advance(lex); *t = token_make(lex, TOK_MINUS); return 1;
        case '*': lexer_advance(lex); *t = token_make(lex, TOK_STAR); return 1;
        case '/': lexer_advance(lex); *t = token_make(lex, TOK_SLASH); return 1;
        case '%': lexer_advance(lex); *t = token_make(lex, TOK_PERCENT); return 1;
        case '(': lexer_advance(lex); *t = token_make(lex, TOK_LPAREN); return 1;
        case ')': lexer_advance(lex); *t = token_make(lex, TOK_RPAREN); return 1;
        case '{': lexer_advance(lex); *t = token_make(lex, TOK_LBRACE); return 1;
        case '}': lexer_advance(lex); *t = token_make(lex, TOK_RBRACE); return 1;
        case ';': lexer_advance(lex); *t = token_make(lex, TOK_SEMICOLON); return 1;
        case '=':
            if (c2 == '=') {
                lexer_advance(lex); lexer_advance(lex);
                *t = token_make(lex, TOK_EQ);
            } else {
                lexer_advance(lex);
                *t = token_make(lex, TOK_ASSIGN);
            }
            return 1;
        case '!':
            if (c2 == '=') {
                lexer_advance(lex); lexer_advance(lex);
                *t = token_make(lex, TOK_NE);
            } else {
                lexer_advance(lex);
                *t = token_make(lex, TOK_NOT);
            }
            return 1;
        case '<':
            if (c2 == '=') {
                lexer_advance(lex); lexer_advance(lex);
                *t = token_make(lex, TOK_LE);
            } else {
                lexer_advance(lex);
                *t = token_make(lex, TOK_LT);
            }
            return 1;
        case '>':
            if (c2 == '=') {
                lexer_advance(lex); lexer_advance(lex);
                *t = token_make(lex, TOK_GE);
            } else {
                lexer_advance(lex);
                *t = token_make(lex, TOK_GT);
            }
            return 1;
        case '&':
            if (c2 == '&') {
                lexer_advance(lex); lexer_advance(lex);
                *t = token_make(lex, TOK_AND);
                return 1;
            } else {
                fprintf(stderr, "Lex error at %d:%d: expected '&&'\n", lex->line, lex->col);
                *t = token_make(lex, TOK_ERROR);
                return 0;
            }
        case '|':
            if (c2 == '|') {
                lexer_advance(lex); lexer_advance(lex);
                *t = token_make(lex, TOK_OR);
                return 1;
            } else {
                fprintf(stderr, "Lex error at %d:%d: expected '||'\n", lex->line, lex->col);
                *t = token_make(lex, TOK_ERROR);
                return 0;
            }
        default:
            fprintf(stderr, "Lex error at %d:%d: unexpected character '%c' (%d)\n", lex->line, lex->col, c, c);
            lexer_advance(lex);
            *t = token_make(lex, TOK_ERROR);
            return 0;
    }
}

Token lexer_peek_token(Lexer *lex) {
    if (!lex->has_peek) {
        if (!lex->cur) lex->cur = malloc(sizeof(Token));
        lexer_read_token(lex, lex->cur);
        lex->has_peek = 1;
    }
    return *lex->cur;
}

Token lexer_next_token(Lexer *lex) {
    if (lex->has_peek) {
        lex->has_peek = 0;
        return *lex->cur;
    }
    Token t;
    lexer_read_token(lex, &t);
    return t;
}

/* Utility: free str_val if identifier */
void token_free(Token *t) {
    if (t->str_val) { free(t->str_val); t->str_val = NULL; }
}