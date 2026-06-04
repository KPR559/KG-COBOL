       IDENTIFICATION DIVISION.
       PROGRAM-ID. CUST-MAINT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
           COPY CUSTOMER-DATA.
           05  WS-STATUS         PIC X(2).
       PROCEDURE DIVISION.
           IF AML-FLAG = "Y"
               MOVE CUST-STAT-CD TO WS-STATUS
               PERFORM AML-CHECK
           END-IF
           IF KYC-STATUS = "00"
               MOVE CUST-STAT-CD TO WS-STATUS
           END-IF
           CALL "LOAN-PROC" USING CUST-ID CUST-STAT-CD
           CALL "RISK-EVAL" USING CUST-ID
           STOP RUN.
       AML-CHECK SECTION.
           IF CUST-STAT-CD = "CL"
               DISPLAY "Account closed - lifecycle"
           END-IF.
