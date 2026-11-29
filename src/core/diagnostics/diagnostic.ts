import type { Span } from '../common/span';
import { pipe, sortBy, uniqBy } from 'es-toolkit/fp';

export type Severity = 'error' | 'warning';

export type DiagCode =
  | 'E001'
  | 'E002'
  | 'E003'
  | 'E004'
  | 'E005'
  | 'E012'
  | 'E013'
  | 'E105'
  | 'E010'
  | 'E011'
  | 'E101'
  | 'E102'
  | 'E103'
  | 'E104'
  | 'E201'
  | 'E203'
  | 'E204'
  | 'E301'
  | 'E302'
  | 'E303'
  | 'E304'
  | 'E305'
  | 'E306'
  | 'E307'
  | 'E401'
  | 'E402'
  | 'E403'
  | 'W601'
  | 'W602'
  | 'W603';

/**
 * 진단 개체
 */
export class Diagnostic {
  constructor(
    readonly severity: Severity,
    readonly code: DiagCode,
    readonly message: string,
    readonly span: Span,
    readonly help?: string,
  ) {}

  // a.clef:1:21: error[E307]: message (help)
  format(fileName: string): string {
    const { line, col } = this.span;
    const head = `${fileName}:${line}:${col}: ${this.severity}[${this.code}]: ${this.message}`;
    return this.help ? `${head} (${this.help})` : head;
  }
}

export class DiagnosticBag {
  private readonly items: Diagnostic[] = [];
  static readonly MAX_DIAGNOSTIC: number = 50;

  private add(d: Diagnostic) {
    this.items.push(d);
  }

  error(code: DiagCode, span: Span, message: string, help?: string) {
    this.add(new Diagnostic('error', code, message, span, help));
  }

  warn(code: DiagCode, span: Span, message: string, help?: string) {
    this.add(new Diagnostic('warning', code, message, span, help));
  }

  hasErrors(): boolean {
    return this.items.some((d) => d.severity === 'error');
  }

  errorCount(): number {
    return this.items.filter((d) => d.severity === 'error').length;
  }

  sorted(): Diagnostic[] {
    return pipe(
      this.items,
      uniqBy((d) => [d.code, d.span.line, d.span.col, d.message].join('|')), // unique
      sortBy([(d) => d.span.line, (d) => d.span.col, 'code']), // sorted
    );
  }

  capped() {
    const all = this.sorted();
    return {
      shown: all.slice(0, DiagnosticBag.MAX_DIAGNOSTIC),
      hiddenCount: Math.max(0, all.length - DiagnosticBag.MAX_DIAGNOSTIC),
    };
  }
}
