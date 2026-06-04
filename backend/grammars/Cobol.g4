grammar Cobol;

// Minimal COBOL subset grammar for ANTLR — extend for full enterprise COBOL
program
    : identificationDivision dataDivision? procedureDivision? EOF
    ;

identificationDivision
    : 'IDENTIFICATION' 'DIVISION' '.' programIdStatement
    ;

programIdStatement
    : 'PROGRAM-ID' '.' ID '.'?
    ;

dataDivision
    : 'DATA' 'DIVISION' '.' workingStorageSection?
    ;

workingStorageSection
    : 'WORKING-STORAGE' 'SECTION' '.' dataDescriptionEntry*
    ;

dataDescriptionEntry
    : LEVEL ID 'PIC' picClause '.'?
    ;

picClause
    : ID
    | NUMBER
    | STRING
    ;

procedureDivision
    : 'PROCEDURE' 'DIVISION' '.' procedureStatement*
    ;

procedureStatement
    : moveStatement
    | callStatement
    | ifStatement
    | readStatement
    | writeStatement
    | stopStatement
    | copyStatement
    | performStatement
    ;

moveStatement
    : 'MOVE' ID 'TO' ID '.'?
    ;

callStatement
    : 'CALL' STRING 'USING' ID* '.'?
    | 'CALL' ID 'USING' ID* '.'?
    ;

ifStatement
    : 'IF' ID op=( '=' | '>' | '<' ) literal 'END-IF' '.'?
    | 'IF' ID '=' literal procedureStatement* 'END-IF' '.'?
    ;

readStatement
    : 'READ' ID '.'?
    ;

writeStatement
    : 'WRITE' ID '.'?
    ;

stopStatement
    : 'STOP' 'RUN' '.'?
    | 'GOBACK' '.'?
    ;

copyStatement
    : 'COPY' ID '.'?
    ;

performStatement
    : 'PERFORM' ID '.'?
    ;

literal
    : STRING
    | NUMBER
    ;

LEVEL : '01' | '05' | '77' ;
ID    : [a-zA-Z][a-zA-Z0-9-]* ;
STRING: '"' ~["\r\n]* '"' | '\'' ~['\r\n]* '\'' ;
NUMBER: [0-9]+ ;
WS    : [ \t\r\n]+ -> skip ;
COMMENT : '*' ~[\r\n]* -> skip ;
