import list from '../../shared/universities.json'
import type { Catalog, CatalogSubject, Course } from '../types'

/** The one university with a course list and majors (shared/ubc-catalog.json, shared/ubc-majors.json). */
export const UBC = 'University of British Columbia (UBC)'
/** Universities offered in the picker, UBC first. Anyone can also type one that isn't listed. */
export const UNIVERSITIES: string[] = list.universities

/** A university name as stored: trimmed with inner spaces collapsed, or null when it is too short or long. */
export function normalizeUniversity(input: string): string | null {
  const name = input.trim().replace(/\s+/g, ' ')
  if (name.length < 2 || name.length > 100) return null
  return UNIVERSITIES.find(u => u.toLowerCase() === name.toLowerCase()) ?? name
}

/** Missing means UBC: everyone who joined before universities could be picked was at UBC. */
export const universityOf = (settings: { university?: string }) => settings.university || UBC
export const isUbc = (university: string | undefined) => !university || university === UBC
/** "Simon Fraser University (SFU)" → "SFU"; a name without a short form stays whole. */
export const shortSchool = (university: string) => /\(([^)]+)\)\s*$/.exec(university)?.[1] ?? university

/**
 * Another university's "catalog": the courses people there have added, by subject, so classmates find each other's
 * courses. It's open: a subject or number that isn't in it yet can be typed in full.
 */
export function schoolCatalog(courses: Course[]): Catalog {
  const subjects = new Map<string, CatalogSubject>()
  for (const c of courses) {
    const [code, number] = c.code.split(' ')
    const subject = subjects.get(code) ?? { code, title: '', courses: [] }
    subject.courses.push([number, c.title === c.code ? '' : c.title])
    subjects.set(code, subject)
  }
  return { subjects: [...subjects.values()].sort((a, b) => a.code.localeCompare(b.code)), majors: [], open: true }
}
