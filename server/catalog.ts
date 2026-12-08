import type { Express } from 'express'
import catalog from '../shared/ubc-catalog.json'
import majorList from '../shared/ubc-majors.json'
import type { Database } from './db.js'

/** UBC Vancouver subjects with their undergraduate courses (refresh with scripts/fetch-ubc-catalog.py). */
export interface Subject { code: string; title: string; courses: [string, string][] }
export interface Major { name: string; subjects: string[] }

export const SUBJECTS = catalog.subjects as Subject[]
export const MAJORS: Major[] = (majorList.majors as [string, string[]][]).map(([name, subjects]) => ({ name, subjects }))
const TITLES = new Map<string, string>(SUBJECTS.flatMap(s => s.courses.map(([number, title]): [string, string] => [`${s.code} ${number}`, title])))
const MAJOR_NAMES = new Set(MAJORS.map(m => m.name))

export const isMajor = (name: string) => MAJOR_NAMES.has(name)
/** The subject codes a major draws on, like ["CPSC", "MATH", "STAT"]; [] for no major. */
export const majorSubjects = (name: string | undefined) => MAJORS.find(m => m.name === name)?.subjects ?? []
export const courseTitle = (code: string) => TITLES.get(code)
export const subjectOf = (code: string) => code.split(' ')[0]

/** Adds a course if it's new. Its title is the one given, else UBC's, else the code; a better title replaces a bare code. */
export function ensureCourse(db: Database, code: string, title?: string) {
  const given = title?.trim() && title.trim().toUpperCase() !== code ? title.trim() : ''  // "CPSC 320" isn't a title
  const name = given || TITLES.get(code) || code
  db.sql.prepare('INSERT INTO courses VALUES (?,?) ON CONFLICT(code) DO UPDATE SET title=excluded.title WHERE courses.title=courses.code')
    .run(code, name)
}

/** Courses added before titles came from the catalog (title = code) get UBC's title. Runs at startup. */
export function backfillCourseTitles(db: Database) {
  const update = db.sql.prepare('UPDATE courses SET title=? WHERE code=? AND title=code')
  for (const { code } of db.sql.prepare('SELECT code FROM courses WHERE title=code').all() as { code: string }[]) {
    const title = TITLES.get(code)
    if (title) update.run(title, code)
  }
}

export function mountCatalogRoutes(app: Express) {
  const body = JSON.stringify({ subjects: SUBJECTS, majors: MAJORS })
  app.get('/api/catalog', (_req, res) => {
    res.setHeader('Cache-Control', 'private, max-age=86400')
    res.type('application/json').send(body)
  })
}
