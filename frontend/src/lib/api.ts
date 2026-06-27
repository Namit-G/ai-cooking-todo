import { createClient } from "@/lib/supabase/client";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/**
 * Shared fetch helper that retrieves the Supabase JWT and injects it as a
 * Bearer token in the request headers. Handles HTTP status errors.
 */
async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const supabase = createClient();
  const { data: { session } } = await supabase.auth.getSession();
  const token = session?.access_token;

  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  headers.set("Content-Type", "application/json");

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    // Session is invalid or expired
    await supabase.auth.signOut();
    if (typeof window !== "undefined") {
      window.location.href = "/auth?error=session_expired";
    }
    throw new Error("Unauthorized");
  }

  if (response.status === 429) {
    throw new Error("Rate limit exceeded. Please slow down.");
  }

  if (!response.ok) {
    const errorBody = await response.text();
    let errorMessage = `HTTP Error ${response.status}`;
    try {
      const errorJson = JSON.parse(errorBody);
      errorMessage = errorJson.detail || errorMessage;
    } catch {
      if (errorBody) errorMessage = errorBody;
    }
    throw new Error(errorMessage);
  }

  return response.json() as Promise<T>;
}

export interface IngredientItem {
  name: string;
  quantity: string;
  unit: string;
  estimated_price_paise: number;
}

export interface MealItem {
  name: string;
  prep_time_minutes: number;
  steps: string[];
  ingredients: IngredientItem[];
}

export interface SubstitutionRecord {
  original_name: string;
  original_price_paise: number;
  replacement_name: string;
  replacement_price_paise: number;
  reason: string;
  savings_paise: number;
}

export interface GroceryListItem {
  name: string;
  total_quantity: string;
  unit: string;
  price_paise: number;
}

export interface CookingTodoList {
  breakfast: MealItem[];
  lunch: MealItem[];
  dinner: MealItem[];
  grocery_list: GroceryListItem[];
  substitutions_applied: SubstitutionRecord[];
  total_cost_paise: number;
  budget_limit_paise: number;
  is_within_budget: boolean;
}

export interface UserProfile {
  max_daily_budget_in_paise: number;
  allergies: string[];
  dietary_preferences: string[];
  default_servings: number;
  default_address_id: string;
}

export interface UserProfileUpdate {
  max_daily_budget_in_paise?: number;
  allergies?: string[];
  dietary_preferences?: string[];
  default_servings?: number;
}

export interface MealPlanResponse {
  id: string;
  context: string;
  plan: CookingTodoList;
  created_at: string;
}

export interface MealPlanListItem {
  id: string;
  context: string;
  total_cost_paise: number;
  is_within_budget: boolean;
  created_at: string;
}

// API methods
export const api = {
  getProfile: () => apiFetch<UserProfile>("/api/profile"),
  
  updateProfile: (profile: UserProfileUpdate) =>
    apiFetch<UserProfile>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(profile),
    }),
    
  createMealPlan: (context: string) =>
    apiFetch<MealPlanResponse>("/api/meal-plans", {
      method: "POST",
      body: JSON.stringify({ context }),
    }),
    
  getMealPlans: (limit = 10, offset = 0) =>
    apiFetch<MealPlanListItem[]>(`/api/meal-plans?limit=${limit}&offset=${offset}`),
    
  getMealPlan: (id: string) => apiFetch<MealPlanResponse>(`/api/meal-plans/${id}`),
};
