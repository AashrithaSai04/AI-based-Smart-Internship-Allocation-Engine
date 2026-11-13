// api.js - Updated for backend integration

// Keep the legacy mock matcher for callers that do not provide a job index.
import { mockMatchStudents } from './mockApi';

// Base API configuration
const API_BASE_URL = 'http://localhost:5000'; // Backend Flask server

const getCsrfToken = () =>
  document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith('csrf_token='))
    ?.split('=')[1] || '';

const apiFetch = (url, options = {}) => {
  const method = (options.method || 'GET').toUpperCase();
  const headers = { ...(options.headers || {}) };
  const csrfToken = getCsrfToken();
  if (method !== 'GET' && csrfToken) {
    headers['X-CSRF-Token'] = decodeURIComponent(csrfToken);
  }
  return fetch(url, { ...options, credentials: 'include', headers });
};

export const getInternships = async () => {
  const response = await apiFetch(`${API_BASE_URL}/get_internships`);
  if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
  return response.json();
};

export const getAdminDashboardStats = async () => {
  const response = await apiFetch(`${API_BASE_URL}/admin/dashboard/stats`);
  if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
  return response.json();
};

// Match internships for a student resume
export const matchInternships = async (resumeIndex, topN = 15) => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/match_internships`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        resume_index: resumeIndex,
        top_n: topN
      })
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error matching internships:', error);
    throw error;
  }
};

// Match resumes for a job/internship
   export const matchResumes = async (jobIndex, weights = {}, topN = 15) => {
     try {
       const response = await apiFetch(`${API_BASE_URL}/match_resumes`, {
         method: 'POST',
         headers: {
           'Content-Type': 'application/json',
         },
         body: JSON.stringify({
           job_index: jobIndex,
           top_n: topN,
           w_skills: weights.skills ?? 0.7,
           w_location: weights.location ?? 0.1,
           w_social_cat: weights.socialCat ?? 0.1,
           w_past_part: weights.pastPart ?? 0.1
         })
       });
 
       if (!response.ok) {
         throw new Error(`HTTP error! status: ${response.status}`);
       }
 
       return await response.json();
     } catch (error) {
       console.error('Error matching resumes:', error);
       throw error;
     }
   };

// Legacy function for backward compatibility
export const matchStudents = async (criteria) => {
  try {
    // Check if criteria includes job_index for real backend call
    if (criteria && criteria.jobIndex !== undefined) {
      return await matchResumes(criteria.jobIndex, criteria.topN || 15);
    }
    // Fallback to mock data
    return await mockMatchStudents(criteria);
  } catch (error) {
    console.error('Error matching students:', error);
    throw error;
  }
};

export const submitApplication = (internshipId, data) =>
  submitInternshipApplication({ ...data, internship_id: internshipId });

// Upload and match resume text (new function)
export const uploadResumeAndMatch = async (resumeText) => {
  try {
    const file = new File([resumeText], 'resume.txt', { type: 'text/plain' });
    const result = await uploadResumeFile(file, { instantMatch: true });
    return result.instant_matches || [];
  } catch (error) {
    console.error('Error uploading resume and matching:', error);
    throw error;
  }
};

// Add other functions as needed (e.g., login, register) and mock them as well
export const registerUser = async (formData) => {
  const response = await apiFetch(`${API_BASE_URL}/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: formData.name, email: formData.email, password: formData.password }),
  });
  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(errorBody.error || `HTTP error! status: ${response.status}`);
  }
  return response.json();
};

export const loginUser = async (formData) => {
  const response = await apiFetch(`${API_BASE_URL}/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: formData.email, password: formData.password }),
  });
  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(errorBody.error || `HTTP error! status: ${response.status}`);
  }
  return response.json();
};
/*
    const mockToken = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMjM0NSIsImlhdCI6MTY3ODkwMTIzNH0.S-gTjY6wD6hW5z_Iu-0jV-R2QyG-8b9D-Y2Qf5y5ZtY";
    localStorage.setItem('token', mockToken);
    return { status: 200, message: 'Login successful' };
};
*/

export const getCurrentUser = async () => {
  const response = await apiFetch(`${API_BASE_URL}/me`);
  if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
  return response.json();
};

export const logoutUser = async () => {
  const response = await apiFetch(`${API_BASE_URL}/logout`, { method: 'POST' });
  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(errorBody.error || `HTTP error! status: ${response.status}`);
  }
  return response.json();
};

// New API functions for file upload and deadline management

// Upload resume file (PDF/DOCX) with optional instant matching
export const uploadResumeFile = async (file, options = {}) => {
  try {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('instant_match', options.instantMatch || 'false');
    formData.append('top_n', options.topN || 10);
    formData.append('location', options.location || '');
    formData.append('social_category', options.socialCategory || 'General');
    formData.append('past_participation', options.pastParticipation || 0);

    const response = await apiFetch(`${API_BASE_URL}/upload_resume`, {
      method: 'POST',
      body: formData
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error uploading resume file:', error);
    throw error;
  }
};

// Submit application for internship (with deadline support)
export const submitInternshipApplication = async (applicationData) => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/submit_application`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(applicationData)
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error submitting application:', error);
    throw error;
  }
};

// Student-only AI assistant for internship guidance
export const studentChat = async (chatPayload) => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/student/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(chatPayload),
    });

    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.error || `HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error getting student chat response:', error);
    throw error;
  }
};

// Set deadline for internship applications
export const setDeadline = async (internshipId, deadline) => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/set_deadline`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        internship_id: internshipId,
        deadline: deadline
      })
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error setting deadline:', error);
    throw error;
  }
};

// Get all applications or filter by internship
export const getApplications = async (internshipId = null) => {
  try {
    let url = `${API_BASE_URL}/get_applications`;
    if (internshipId) {
      url += `?internship_id=${internshipId}`;
    }

    const response = await apiFetch(url);

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error fetching applications:', error);
    throw error;
  }
};

// Process deadline-based matching
export const processDeadlineMatching = async (internshipId) => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/process_deadline_matching`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        internship_id: internshipId
      })
    });

    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.error || `HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error processing deadline matching:', error);
    throw error;
  }
};

// Additional admin functions for application management
export const setApplicationDeadline = async (data) => {
  try {
    const response = await apiFetch(`${API_BASE_URL}/set_deadline`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(data)
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('Error setting application deadline:', error);
    throw error;
  }
};

export const triggerBatchMatching = async (internshipId) => {
  if (internshipId === undefined || internshipId === null || internshipId === '') {
    throw new Error('Select an internship before processing deadline matching.');
  }
  return processDeadlineMatching(internshipId);
};
