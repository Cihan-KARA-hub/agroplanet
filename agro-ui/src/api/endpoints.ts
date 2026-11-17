// Kaynak bazında API çağrıları. Bileşenler fetch bilmez, yalnızca bunları kullanır.
import { api } from './client'
import type {
  Field, FieldEvent, FieldEventInput, FieldInput, Irrigation, IrrigationInput, Season, SeasonAnalysis, SeasonInput,
  User,
} from './types'

export const usersApi = {
  create: (input: { email: string; fullName: string; phone?: string }) => api.post<User>('/api/users', input),
  me: () => api.get<User>('/api/users/me'),
  /** Girişte: bu numarada bir kullanıcı var mı. */
  find: (id: number) => api.get<User>('/api/users/me', { asUser: id }),
}

export const fieldsApi = {
  list: (includeArchived = false) => api.get<Field[]>(`/api/fields?includeArchived=${includeArchived}`),
  get: (id: number) => api.get<Field>(`/api/fields/${id}`),
  create: (input: FieldInput) => api.post<Field>('/api/fields', input),
  update: (id: number, input: Partial<FieldInput>) => api.patch<Field>(`/api/fields/${id}`, input),
  archive: (id: number) => api.delete(`/api/fields/${id}`),
}

export const seasonsApi = {
  listForField: (fieldId: number) => api.get<Season[]>(`/api/fields/${fieldId}/seasons`),
  create: (fieldId: number, input: SeasonInput & { crop: Season['crop'] }) =>
    api.post<Season>(`/api/fields/${fieldId}/seasons`, input),
  update: (id: number, input: SeasonInput) => api.put<Season>(`/api/seasons/${id}`, input),
  delete: (id: number) => api.delete(`/api/seasons/${id}`),
  analysis: (id: number) => api.get<SeasonAnalysis>(`/api/seasons/${id}/analysis`),
}

export const irrigationsApi = {
  listForSeason: (seasonId: number) => api.get<Irrigation[]>(`/api/seasons/${seasonId}/irrigations`),
  create: (seasonId: number, input: IrrigationInput) =>
    api.post<Irrigation>(`/api/seasons/${seasonId}/irrigations`, input),
  update: (id: number, input: IrrigationInput) => api.put<Irrigation>(`/api/irrigations/${id}`, input),
  delete: (id: number) => api.delete(`/api/irrigations/${id}`),
}

export const eventsApi = {
  listForField: (fieldId: number) => api.get<FieldEvent[]>(`/api/fields/${fieldId}/events`),
  create: (fieldId: number, input: FieldEventInput) => api.post<FieldEvent>(`/api/fields/${fieldId}/events`, input),
  update: (id: number, input: FieldEventInput) => api.put<FieldEvent>(`/api/events/${id}`, input),
  delete: (id: number) => api.delete(`/api/events/${id}`),
}
