import { attempt } from 'es-toolkit';
import { readFileSync } from 'node:fs';
import { parseArgs } from 'node:util';

const USAGE = 'usage: clef (--phase lex|parse|sema|ir | --emit stage) [-O0] [-o out.mid] <file>';
const PHASES = ['lex', 'parse', 'sema', 'ir'];
const EMITS = ['ast', 'ast-opt', 'hir', 'hir-opt'];

function readInput() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      phase: { type: 'string' },
      emit: { type: 'string' },
      opt: { type: 'string', short: 'O' },
      out: { type: 'string', short: 'o' },
    },
  });
  const { phase, emit } = values;

  const [path, ...rest] = positionals;

  const stage = phase ?? emit;
  const allowed = phase === undefined ? EMITS : PHASES;
  const both = phase !== undefined && emit !== undefined;

  if (
    path === undefined ||
    rest.length > 0 ||
    stage === undefined ||
    both ||
    !allowed.includes(stage)
  ) {
    throw new Error(USAGE);
  }

  return { path, stage, text: readFileSync(path, 'utf8') };
}

// 입력 오류는 사용자의 잘못이라 2, 그 밖의 예외는 컴파일러 고장이라 1이다.
function main(): number {
  const [error, input] = attempt<ReturnType<typeof readInput>, Error>(readInput);

  if (error) {
    console.error(`clef: ${error.message}`);
    return 2;
  }

  // TODO: Compiler를 부르고, 오류 진단이 있으면 2, 성공하면 결과를 출력하고 0
  throw new Error(`'${input.stage}' is not implemented yet (${input.path})`);
}

process.exitCode = await Promise.resolve()
  .then(main)
  .catch((e: unknown) => {
    console.error(`clef: internal compiler error: ${e instanceof Error ? e.message : String(e)}`);
    return 1;
  });
