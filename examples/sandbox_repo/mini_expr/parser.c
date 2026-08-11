#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "token.h"
#include "ast.h"
#include "lexer.h"

/* Parser state */
typedef struct {
    Lexer *lex;
    Token peek;
    int has_peek;
} Parser;

Parser *parser_new(Lexer *lex) {
    Parser *p = malloc(sizeof(Parser));
    p->lex = lex;
    p->has_peek = 0;
    return p;
}

static Token parser_peek(Parser *p) {
    if (!p->has_peek) {
        p->peek = lexer_next_token(p->lex);
        p->has_peek = 1;
    }
    return p->peek;
}

static Token parser_next(Parser *p) {
    if (p->has_peek) {
        p->has_peek = 0;
        return p->peek;
    }
    return lexer_next_token(p->lex);
}

static void parser_error(Parser *p, const char *msg) {
    Token t = parser_peek(p);
    fprintf(stderr, "Parse error at %d:%d: %s\n", t.line, t.col, msg);
    exit(1);
}

static void expect(Parser *p, TokenKind kind) {
    Token t = parser_next(p);
    if (t.kind != kind) {
        fprintf(stderr, "Parse error at %d:%d: expected token kind %d, got %d\n", t.line, t.col, kind, t.kind);
        exit(1);
    }
    token_free(&t);
}

/* Forward declarations */
static ASTNode *parse_expr(Parser *p);
static ASTNode *parse_stmt(Parser *p);
static ASTNode *parse_stmt_list(Parser *p);

/* factor := INTEGER | IDENTIFIER | '(' expr ')' | '!' factor | '-' factor
            | PRINT '(' expr ')' | ABS '(' expr ')' */
static ASTNode *parse_factor(Parser *p) {
    Token t = parser_peek(p);
    ASTNode *node = NULL;
    switch (t.kind) {
        case TOK_INTEGER: {
            t = parser_next(p);
            node = ast_new_node(NODE_INTEGER);
            node->int_val = t.int_val;
            node->token = t;
            break;
        }
        case TOK_IDENTIFIER: {
            t = parser_next(p);
            node = ast_new_node(NODE_IDENTIFIER);
            node->name = strdup(t.str_val);
            node->token = t;
            token_free(&t);
            break;
        }
        case TOK_LPAREN:
            parser_next(p); /* consume '(' */
            node = parse_expr(p);
            expect(p, TOK_RPAREN);
            break;
        case TOK_NOT: {
            t = parser_next(p);
            node = ast_new_node(NODE_UNARY);
            node->token = t;
            node->left = parse_factor(p);
            node->int_val = 1; /* flag for NOT */
            break;
        }
        case TOK_MINUS: {
            t = parser_next(p);
            node = ast_new_node(NODE_UNARY);
            node->token = t;
            node->left = parse_factor(p);
            node->int_val = 0; /* flag for NEG */
            break;
        }
        case TOK_PRINT: {
            t = parser_next(p);
            node = ast_new_node(NODE_PRINT);
            node->token = t;
            expect(p, TOK_LPAREN);
            node->left = parse_expr(p);
            expect(p, TOK_RPAREN);
            break;
        }
        case TOK_ABS: {
            t = parser_next(p);
            node = ast_new_node(NODE_ABS);
            node->token = t;
            expect(p, TOK_LPAREN);
            node->left = parse_expr(p);
            expect(p, TOK_RPAREN);
            break;
        }
        default:
            parser_error(p, "unexpected token in factor");
            return NULL;
    }
    return node;
}

/* term := factor (('*' | '/' | '%') factor)* */
static ASTNode *parse_term(Parser *p) {
    ASTNode *node = parse_factor(p);
    while (1) {
        Token t = parser_peek(p);
        if (t.kind == TOK_STAR || t.kind == TOK_SLASH || t.kind == TOK_PERCENT) {
            parser_next(p);
            ASTNode *right = parse_factor(p);
            ASTNode *bin = ast_new_node(NODE_BINOP);
            bin->token = t;
            bin->left = node;
            bin->right = right;
            node = bin;
        } else {
            break;
        }
    }
    return node;
}

/* additive := term (('+' | '-') term)* */
static ASTNode *parse_additive(Parser *p) {
    ASTNode *node = parse_term(p);
    while (1) {
        Token t = parser_peek(p);
        if (t.kind == TOK_PLUS || t.kind == TOK_MINUS) {
            parser_next(p);
            ASTNode *right = parse_term(p);
            ASTNode *bin = ast_new_node(NODE_BINOP);
            bin->token = t;
            bin->left = node;
            bin->right = right;
            node = bin;
        } else {
            break;
        }
    }
    return node;
}

/* relational := additive (('<' | '<=' | '>' | '>=') additive)* */
static ASTNode *parse_relational(Parser *p) {
    ASTNode *node = parse_additive(p);
    while (1) {
        Token t = parser_peek(p);
        if (t.kind == TOK_LT || t.kind == TOK_LE || t.kind == TOK_GT || t.kind == TOK_GE) {
            parser_next(p);
            ASTNode *right = parse_additive(p);
            ASTNode *bin = ast_new_node(NODE_BINOP);
            bin->token = t;
            bin->left = node;
            bin->right = right;
            node = bin;
        } else {
            break;
        }
    }
    return node;
}

/* equality := relational (('==' | '!=') relational)* */
static ASTNode *parse_equality(Parser *p) {
    ASTNode *node = parse_relational(p);
    while (1) {
        Token t = parser_peek(p);
        if (t.kind == TOK_EQ || t.kind == TOK_NE) {
            parser_next(p);
            ASTNode *right = parse_relational(p);
            ASTNode *bin = ast_new_node(NODE_BINOP);
            bin->token = t;
            bin->left = node;
            bin->right = right;
            node = bin;
        } else {
            break;
        }
    }
    return node;
}

/* logical_and := equality (('&&') equality)* */
static ASTNode *parse_logical_and(Parser *p) {
    ASTNode *node = parse_equality(p);
    while (1) {
        Token t = parser_peek(p);
        if (t.kind == TOK_AND) {
            parser_next(p);
            ASTNode *right = parse_equality(p);
            ASTNode *bin = ast_new_node(NODE_BINOP);
            bin->token = t;
            bin->left = node;
            bin->right = right;
            node = bin;
        } else {
            break;
        }
    }
    return node;
}

/* logical_or := logical_and (('||') logical_and)* */
static ASTNode *parse_logical_or(Parser *p) {
    ASTNode *node = parse_logical_and(p);
    while (1) {
        Token t = parser_peek(p);
        if (t.kind == TOK_OR) {
            parser_next(p);
            ASTNode *right = parse_logical_and(p);
            ASTNode *bin = ast_new_node(NODE_BINOP);
            bin->token = t;
            bin->left = node;
            bin->right = right;
            node = bin;
        } else {
            break;
        }
    }
    return node;
}

/* expr := logical_or ('=' expr)? */
static ASTNode *parse_expr(Parser *p) {
    ASTNode *node = parse_logical_or(p);
    if (parser_peek(p).kind == TOK_ASSIGN) {
        if (node->kind != NODE_IDENTIFIER) {
            fprintf(stderr, "Parse error at %d:%d: left side of assignment must be an identifier\n",
                    node->token.line, node->token.col);
            exit(1);
        }
        Token t = parser_next(p); /* consume '=' */
        ASTNode *assign = ast_new_node(NODE_ASSIGN);
        assign->name = strdup(node->name);
        assign->token = t;
        assign->right = parse_expr(p);
        ast_free(node);
        return assign;
    }
    return node;
}

/* if_stmt := IF '(' expr ')' '{' stmt_list '}' ( ELSE '{' stmt_list '}' )? */
static ASTNode *parse_if_stmt(Parser *p) {
    Token t = parser_next(p); /* IF */
    expect(p, TOK_LPAREN);
    ASTNode *cond = parse_expr(p);
    expect(p, TOK_RPAREN);
    expect(p, TOK_LBRACE);
    ASTNode *then_body = parse_stmt_list(p);
    expect(p, TOK_RBRACE);
    ASTNode *else_body = NULL;
    if (parser_peek(p).kind == TOK_ELSE) {
        parser_next(p);
        expect(p, TOK_LBRACE);
        else_body = parse_stmt_list(p);
        expect(p, TOK_RBRACE);
    }
    ASTNode *node = ast_new_node(NODE_IF);
    node->token = t;
    node->cond = cond;
    node->then_body = then_body;
    node->else_body = else_body;
    return node;
}

/* while_stmt := WHILE '(' expr ')' '{' stmt_list '}' */
static ASTNode *parse_while_stmt(Parser *p) {
    Token t = parser_next(p); /* WHILE */
    expect(p, TOK_LPAREN);
    ASTNode *cond = parse_expr(p);
    expect(p, TOK_RPAREN);
    expect(p, TOK_LBRACE);
    ASTNode *body = parse_stmt_list(p);
    expect(p, TOK_RBRACE);
    ASTNode *node = ast_new_node(NODE_WHILE);
    node->token = t;
    node->cond = cond;
    node->then_body = body;
    return node;
}

/* stmt := expr ';' | if_stmt | while_stmt | ';' */
static ASTNode *parse_stmt(Parser *p) {
    Token t = parser_peek(p);
    if (t.kind == TOK_SEMICOLON) {
        parser_next(p);
        ASTNode *node = ast_new_node(NODE_EMPTY);
        node->token = t;
        return node;
    }
    if (t.kind == TOK_IF) {
        return parse_if_stmt(p);
    }
    if (t.kind == TOK_WHILE) {
        return parse_while_stmt(p);
    }
    /* expression statement (includes assignment now) */
    ASTNode *node = parse_expr(p);
    expect(p, TOK_SEMICOLON);
    return node;
}

/* stmt_list := stmt* */
static ASTNode *parse_stmt_list(Parser *p) {
    ASTNode *head = NULL;
    ASTNode *tail = NULL;
    while (parser_peek(p).kind != TOK_RBRACE && parser_peek(p).kind != TOK_EOF) {
        ASTNode *stmt = parse_stmt(p);
        if (!head) {
            head = stmt;
            tail = stmt;
        } else {
            tail->next = stmt;
            tail = stmt;
        }
    }
    if (!head) {
        head = ast_new_node(NODE_EMPTY);
    }
    return head;
}

/* program := stmt_list EOF */
ASTNode *parse_program(Parser *p) {
    ASTNode *stmts = parse_stmt_list(p);
    Token t = parser_peek(p);
    if (t.kind != TOK_EOF) {
        parser_error(p, "unexpected token after statements");
    }
    ASTNode *prog = ast_new_node(NODE_STMT_LIST);
    prog->left = stmts;
    return prog;
}

void parser_free(Parser *p) {
    free(p);
}