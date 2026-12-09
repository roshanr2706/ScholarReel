import type { Express } from 'express'
import catalog from '../shared/ubc-catalog.json'
import majorList from '../shared/ubc-majors.json'
import type { Database } from './db.js'
import { UBC, isUbc } from '../src/lib/universities.js'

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

/**
 * Adds a course at a university if it's new there. Its title is the one given, else UBC's (for a UBC course), else
 * the code; a better title replaces a bare code. Another university's course never gets UBC's title: SFU's MATH 100
 * isn't UBC's. The code also goes in the shared list of codes that reels refer to.
 */
export function ensureCourse(db: Database, code: string, title?: string, university: string = UBC) {
  const given = title?.trim() && title.trim().toUpperCase() !== code ? title.trim() : ''  // "CPSC 320" isn't a title
  const name = given || (isUbc(university) ? TITLES.get(code) : undefined) || code
  db.sql.prepare('INSERT OR IGNORE INTO courses (code, title) VALUES (?,?)').run(code, name)
  db.sql.prepare(`INSERT INTO school_courses (school, code, title) VALUES (?,?,?)
    ON CONFLICT(school, code) DO UPDATE SET title=excluded.title WHERE school_courses.title=school_courses.code`)
    .run(university, code, name)
}

/** Renames a course at a university (the admin's call), adding it if it's new. */
export function renameCourse(db: Database, code: string, title: string, university: string) {
  db.sql.prepare('INSERT OR IGNORE INTO courses (code, title) VALUES (?,?)').run(code, title)
  db.sql.prepare('INSERT INTO school_courses (school, code, title) VALUES (?,?,?) ON CONFLICT(school, code) DO UPDATE SET title=excluded.title')
    .run(university, code, title)
}

/** UBC courses added before titles came from the catalog (title = code) get UBC's title. Runs at startup. */
export function backfillCourseTitles(db: Database) {
  const update = db.sql.prepare('UPDATE school_courses SET title=? WHERE school=? AND code=? AND title=code')
  for (const { code } of db.sql.prepare('SELECT code FROM school_courses WHERE school=? AND title=code').all(UBC) as { code: string }[]) {
    const title = TITLES.get(code)
    if (title) update.run(title, UBC, code)
  }
}

export function mountCatalogRoutes(app: Express) {
  const body = JSON.stringify({ subjects: SUBJECTS, majors: MAJORS })
  app.get('/api/catalog', (_req, res) => {
    res.setHeader('Cache-Control', 'private, max-age=86400')
    res.type('application/json').send(body)
  })
}
