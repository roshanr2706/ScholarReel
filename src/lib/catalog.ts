import { useEffect, useMemo, useState } from 'react'
import type { Catalog } from '../types'
import { request } from './api'
import { useStore } from '../store'
import { isUbc, schoolCatalog } from './universities'

let loading: Promise<Catalog> | null = null

/** The UBC catalog, fetched once per page load and shared; null until it arrives. */
export function useCatalog(): Catalog | null {
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  useEffect(() => {
    let live = true
    loading ??= request<Catalog>('/api/catalog').catch(error => { loading = null; throw error })
    loading.then(found => { if (live) setCatalog(found) }).catch(() => {})
    return () => { live = false }
  }, [])
  return catalog
}

const squash = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, '')

/** Subjects matching what someone typed: code prefix first ("cps"), then words in the title ("computer"). */
export function matchSubjects(catalog: Catalog, query: string, limit = 8) {
  const q = squash(query)
  if (!q) return []
  const byCode = catalog.subjects.filter(s => squash(s.code).startsWith(q))
  const byTitle = catalog.subjects.filter(s => !byCode.includes(s) && squash(s.title).includes(q))
  return [...byCode, ...byTitle].slice(0, limit)
}

/** Majors whose name contains every typed word, in list order. */
export function matchMajors(catalog: Catalog, query: string) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  return catalog.majors.filter(m => words.every(w => m.name.toLowerCase().includes(w)))
}

/** The course list for this person's university: UBC's catalog, or what people at their university added. */
export function useSchoolCatalog(): Catalog | null {
  const { state } = useStore()
  const ubc = useCatalog()
  const other = useMemo(() => isUbc(state.university) ? null : schoolCatalog(state.courses), [state.courses, state.university])
  return isUbc(state.university) ? ubc : other
}
