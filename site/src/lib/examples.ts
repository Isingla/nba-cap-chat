// Example questions, shuffled. None comes back until all were shown, also after the page is closed and opened again.
const SHOWN = 'askgm-examples-shown'

function remembered(): string[] {
  try {
    const found: unknown = JSON.parse(localStorage.getItem(SHOWN) ?? '[]')
    return Array.isArray(found) ? found.filter((one) => typeof one === 'string') : []
  } catch {
    return [] // private windows can refuse
  }
}

function remember(shown: string[]) {
  try {
    localStorage.setItem(SHOWN, JSON.stringify(shown))
  } catch {
    // then it only remembers while the page is open
  }
}

export class Examples {
  private shown: string[]

  constructor(private readonly bank: string[]) {
    this.shown = remembered().filter((one) => bank.includes(one))
  }

  next(): string {
    let left = this.bank.filter((one) => !this.shown.includes(one))
    if (!left.length) {
      const last = this.shown.at(-1)
      left = this.bank.length > 1 ? this.bank.filter((one) => one !== last) : this.bank
      this.shown = []
    }
    const one = left[Math.floor(Math.random() * left.length)] ?? ''
    this.shown.push(one)
    remember(this.shown)
    return one
  }
}
