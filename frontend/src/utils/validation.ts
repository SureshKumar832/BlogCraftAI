import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

export const registerSchema = z
  .object({
    name: z.string().min(2, "Name must be at least 2 characters.").max(120),
    email: z.string().email("Enter a valid email address."),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters.")
      .regex(/[A-Z]/, "Include at least one uppercase letter.")
      .regex(/[a-z]/, "Include at least one lowercase letter.")
      .regex(/\d/, "Include at least one number."),
    confirmPassword: z.string(),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  });

export const createBlogSchema = z.object({
  topic: z.string().min(3, "Enter a clear blog topic (min 3 characters).").max(400),
  audience: z.string().min(2, "Target audience is required.").max(300),
  purpose: z.string().min(2, "Purpose is required.").max(160),
  tone: z.string().min(2, "Tone is required.").max(160),
  category: z.string().min(2, "Category is required.").max(120),
  complexity: z.enum(["Beginner", "Intermediate", "Advanced", "Expert"]),
  word_count_target: z.coerce
    .number()
    .int()
    .min(400, "Minimum 400 words.")
    .max(6000, "Maximum 6,000 words."),
  keywordsText: z.string().max(600).optional(),
  special_instructions: z.string().max(4000).optional(),
  enable_web_research: z.boolean().default(false),
  include_faq: z.boolean().default(true),
});

export const settingsSchema = z.object({
  preferred_model: z.string().optional(),
  default_audience: z.string().min(2).max(200),
  default_tone: z.string().min(2).max(120),
  default_purpose: z.string().min(2).max(120),
  default_complexity: z.string().min(2).max(60),
  default_word_count: z.coerce.number().int().min(400).max(6000),
  default_instructions: z.string().max(2000).optional(),
});

export type LoginFormValues = z.infer<typeof loginSchema>;
export type RegisterFormValues = z.infer<typeof registerSchema>;
export type CreateBlogFormValues = z.infer<typeof createBlogSchema>;
export type SettingsFormValues = z.infer<typeof settingsSchema>;
