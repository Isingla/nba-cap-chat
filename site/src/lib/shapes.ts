// Reads the files in answer-shapes/, the same ones the engine's tests read. An answer that doesn't fit them is never drawn.
// It knows the same few words as src/nba_cap/shapes.py, and stops on any other.
import answer from '@shapes/answer.json'
import form from '@shapes/form.json'
import notChecked from '@shapes/not-checked.json'
import question from '@shapes/question.json'
import shared from '@shapes/shared.json'
import signing from '@shapes/signing.json'
import trade from '@shapes/trade.json'

type Json = null | boolean | number | string | Json[] | { [name: string]: Json }
type Shape = { [word: string]: any }
type Files = Record<string, Shape>

const FILES: Files = {
  'answer.json': answer,
  'form.json': form,
  'not-checked.json': notChecked,
  'question.json': question,
  'shared.json': shared,
  'signing.json': signing,
  'trade.json': trade,
}
const KNOWN = new Set(
  '$schema $defs description $ref type required properties additionalProperties items enum const pattern oneOf allOf'.split(' '),
)

const isGroup = (value: unknown): value is Record<string, Json> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)
const has = (value: object, name: string) => Object.prototype.hasOwnProperty.call(value, name)
const TYPES: Record<string, (value: unknown) => boolean> = {
  object: isGroup,
  array: Array.isArray,
  string: (value) => typeof value === 'string',
  integer: Number.isInteger,
  number: (value) => typeof value === 'number',
  boolean: (value) => typeof value === 'boolean',
  null: (value) => value === null,
}

/** A shape and the file it is in, because "#/$defs/team" is about its own file. */
class Place {
  constructor(
    readonly file: string,
    readonly shape: Shape,
  ) {
    const odd = Object.keys(shape).find((word) => !KNOWN.has(word))
    if (odd) throw new Error(`${file} uses "${odd}", which the page can't read`)
  }

  at(shape: Shape): Place {
    return new Place(this.file, shape)
  }

  target(): Place {
    const [file, path = ''] = (this.shape.$ref as string).split('#')
    const name = file || this.file
    let part: Shape | undefined = FILES[name]
    for (const step of path.split('/').slice(1)) part = part?.[step]
    if (!part) throw new Error(`${this.file} is about ${this.shape.$ref}, which isn't there`)
    return new Place(name, part)
  }

  fits(value: unknown): boolean {
    const { shape } = this
    if (shape.$ref && !this.target().fits(value)) return false
    if (shape.allOf && !shape.allOf.every((one: Shape) => this.at(one).fits(value))) return false
    if (shape.oneOf && shape.oneOf.filter((one: Shape) => this.at(one).fits(value)).length !== 1) return false
    if (shape.type && ![shape.type].flat().some((one: string) => TYPES[one]?.(value))) return false
    if (has(shape, 'const') && value !== shape.const) return false
    if (shape.enum && !shape.enum.includes(value)) return false
    if (shape.pattern && !(typeof value === 'string' && new RegExp(shape.pattern, 'u').test(value))) return false
    if (Array.isArray(value)) return !shape.items || value.every((one) => this.at(shape.items).fits(one))
    if (!isGroup(value)) return true
    const fields: Shape = shape.properties ?? {}
    return (
      (shape.required ?? []).every((name: string) => has(value, name)) &&
      Object.entries(value).every(([name, one]) => {
        if (has(fields, name)) return this.at(fields[name]).fits(one)
        return !shape.additionalProperties || this.at(shape.additionalProperties).fits(one)
      })
    )
  }
}

const file = (name: string) => new Place(name, FILES[name]!)
const MOVES = ['trade.json', 'signing.json', 'not-checked.json'].map(file)

/** The file for this kind of move, as shapes.py picks it. */
function forMove(move: { kind: string }): Place | undefined {
  return MOVES.find(({ shape }) => {
    const kind = shape.properties.kind
    return (kind.enum ?? [kind.const]).includes(move.kind)
  })
}

/** Whether the page can read all of it: the answers to a form, and every move and question in them. */
export function canRead(answers: unknown): boolean {
  if (!file('form.json').fits(answers)) return false
  return (answers as any).answers.every(({ answer }: any) => {
    if (answer === null) return true
    return (
      file('answer.json').fits(answer) &&
      answer.moves.every((move: any) => forMove(move)?.fits(move)) &&
      answer.questions.every((one: any) => file('question.json').fits(one))
    )
  })
}
