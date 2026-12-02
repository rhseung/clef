# Diagnostics

Every diagnostic is one line:

```text
file:line:column: error[CODE]: message
```

Warnings use `warning` instead of `error` and do not change the exit code.

| Code | Severity | Meaning                                            | Example                                       |
| ---- | -------- | -------------------------------------------------- | --------------------------------------------- |
| E001 | error    | unexpected character                               | [E001.clef](../tests/golden/errors/E001.clef) |
| E002 | error    | invalid note                                       | [E002.clef](../tests/golden/errors/E002.clef) |
| E003 | error    | invalid interval                                   | [E003.clef](../tests/golden/errors/E003.clef) |
| E004 | error    | integer literal too large                          | [E004.clef](../tests/golden/errors/E004.clef) |
| E005 | error    | empty program                                      | [E005.clef](../tests/golden/errors/E005.clef) |
| E010 | error    | unexpected token                                   | [E010.clef](../tests/golden/errors/E010.clef) |
| E011 | error    | unclosed bracket                                   | [E011.clef](../tests/golden/errors/E011.clef) |
| E012 | error    | length with zero numerator or denominator          | [E012.clef](../tests/golden/errors/E012.clef) |
| E013 | error    | nesting too deep                                   | [E013.clef](../tests/golden/errors/E013.clef) |
| E101 | error    | undefined name                                     | [E101.clef](../tests/golden/errors/E101.clef) |
| E102 | error    | duplicate header                                   | [E102.clef](../tests/golden/errors/E102.clef) |
| E103 | error    | name defined twice                                 | [E103.clef](../tests/golden/errors/E103.clef) |
| E104 | error    | unknown instrument                                 | [E104.clef](../tests/golden/errors/E104.clef) |
| E105 | error    | header value out of range                          | [E105.clef](../tests/golden/errors/E105.clef) |
| E201 | error    | operator is not defined for these types            | [E201.clef](../tests/golden/errors/E201.clef) |
| E203 | error    | wrong number or type of arguments                  | [E203.clef](../tests/golden/errors/E203.clef) |
| E204 | error    | function body does not match the return type       | [E204.clef](../tests/golden/errors/E204.clef) |
| E301 | error    | wrong measure length                               | [E301.clef](../tests/golden/errors/E301.clef) |
| E302 | error    | length is not a whole number of ticks              | [E302.clef](../tests/golden/errors/E302.clef) |
| E303 | error    | pitch outside the instrument range                 | [E303.clef](../tests/golden/errors/E303.clef) |
| E304 | error    | tie without a matching note                        | [E304.clef](../tests/golden/errors/E304.clef) |
| E305 | error    | too many tracks                                    | [E305.clef](../tests/golden/errors/E305.clef) |
| E306 | error    | bar line inside a group                            | [E306.clef](../tests/golden/errors/E306.clef) |
| E307 | error    | diatonic transposition of a note outside the scale | [E307.clef](../tests/golden/errors/E307.clef) |
| E401 | error    | recursive function                                 | [E401.clef](../tests/golden/errors/E401.clef) |
| E402 | error    | repeat count is less than 1                        | [E402.clef](../tests/golden/errors/E402.clef) |
| E403 | error    | expansion limit exceeded                           | [E403.clef](../tests/golden/errors/E403.clef) |
| W601 | warning  | unused definition                                  | [W601.clef](../tests/golden/errors/W601.clef) |
| W602 | warning  | no track                                           | [W602.clef](../tests/golden/errors/W602.clef) |
| W603 | warning  | parallel phrases of different lengths              | [W603.clef](../tests/golden/errors/W603.clef) |
