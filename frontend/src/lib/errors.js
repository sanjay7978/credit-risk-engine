import { API_BASE_URL } from '../api/client';

/** User-facing description of a failed POST /assess. */
export function describeAssessError(error) {
  if (error?.status === 0 && error.engineOnline) {
    return {
      title: 'Outcome unknown',
      text: 'The engine is online but returned no readable response, so it is not known whether this assessment was recorded. Check Cases before retrying to avoid a duplicate record.',
    };
  }
  if (error?.status === 0) {
    return {
      title: "Can't reach the decision engine",
      text: `No assessment was made. Check that the API is running at ${API_BASE_URL}.`,
    };
  }
  if (error?.status === 503) {
    return {
      title: 'Decision not recorded',
      text: 'The audit ledger could not be written, so the engine discarded the result. Nothing was recorded. Retry once the database is available.',
      detail: error.message,
    };
  }
  if (error?.status === 422) {
    return { title: 'The engine rejected this application', text: error.message };
  }
  return { title: 'Assessment failed', text: error?.message ?? 'Unexpected error.' };
}
