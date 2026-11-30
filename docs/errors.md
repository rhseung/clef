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
| E101 | error    | undefined name                                     |                                               |
| E102 | error    | duplicate header                                   |                                               |
| E103 | error    | name defined twice                                 |                                               |
| E104 | error    | unknown instrument                                 |                                               |
| E105 | error    | header value out of range                          |                                               |
| E201 | error    | operator is not defined for these types            |                                               |
| E203 | error    | wrong number or type of arguments                  |                                               |
| E204 | error    | function body does not match the return type       |                                               |
| E301 | error    | wrong measure length                               |                                               |
| E302 | error    | length is not a whole number of ticks              |                                               |
| E303 | error    | pitch outside the instrument range                 |                                               |
| E304 | error    | tie without a matching note                        |                                               |
| E305 | error    | too many tracks                                    |                                               |
| E306 | error    | bar line inside a group                            |                                               |
| E307 | error    | diatonic transposition of a note outside the scale |                                               |
| E401 | error    | recursive function                                 |                                               |
| E402 | error    | repeat count is less than 1                        |                                               |
| E403 | error    | expansion limit exceeded                           |                                               |
| W601 | warning  | unused definition                                  |                                               |
| W602 | warning  | no track                                           |                                               |
| W603 | warning  | parallel phrases of different lengths              |                                               |
