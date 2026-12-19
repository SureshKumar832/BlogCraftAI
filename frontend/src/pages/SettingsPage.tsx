import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Cpu, Save, Shield, User } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Badge, Button, Card, Input, Select, Spinner, Textarea } from "@/components/ui";
import { useAuth } from "@/contexts/AuthContext";
import { useToast } from "@/contexts/ToastContext";
import { settingsApi } from "@/services/api";
import type { ModelInfo } from "@/types";
import { settingsSchema, type SettingsFormValues } from "@/utils/validation";
import { extractApiError } from "@/utils/helpers";

export function SettingsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [loading, setLoading] = useState(true);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<SettingsFormValues>({
    resolver: zodResolver(settingsSchema),
  });

  useEffect(() => {
    Promise.all([settingsApi.get(), settingsApi.models()])
      .then(([prefs, modelList]) => {
        setModels(modelList);
        reset({
          preferred_model: prefs.preferred_model || "",
          default_audience: prefs.default_audience,
          default_tone: prefs.default_tone,
          default_purpose: prefs.default_purpose,
          default_complexity: prefs.default_complexity,
          default_word_count: prefs.default_word_count,
          default_instructions: prefs.default_instructions || "",
        });
      })
      .catch((err) => toast.error(extractApiError(err, "Failed to load settings.")))
      .finally(() => setLoading(false));
  }, [reset, toast]);

  const onSubmit = async (values: SettingsFormValues) => {
    try {
      await settingsApi.update({
        preferred_model: values.preferred_model || null,
        default_audience: values.default_audience,
        default_tone: values.default_tone,
        default_purpose: values.default_purpose,
        default_complexity: values.default_complexity,
        default_word_count: values.default_word_count,
        default_instructions: values.default_instructions || "",
      });
      toast.success("Preferences saved.");
    } catch (err) {
      toast.error(extractApiError(err, "Could not save preferences."));
    }
  };

  const selectedModelId = watch("preferred_model");
  const activeModel = models.find((m) => m.id === selectedModelId) || models.find((m) => m.is_default);

  return (
    <div className="min-h-screen flex flex-col bg-zinc-50">
      <Navbar />

      <main className="flex-1 max-w-4xl w-full mx-auto px-4 sm:px-6 py-8 space-y-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-zinc-950">Settings</h1>
          <p className="text-sm text-zinc-500 mt-1">Manage your profile, Groq model preference, and writing defaults.</p>
        </div>

        {loading ? (
          <Spinner label="Loading settings..." />
        ) : (
          <div className="space-y-6">
            {/* Profile Card */}
            <Card className="p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex items-center gap-4">
                <div className="h-12 w-12 rounded-2xl bg-brand-100 text-brand-700 flex items-center justify-center">
                  <User className="h-6 w-6" />
                </div>
                <div>
                  <h2 className="font-semibold text-zinc-900">{user?.name}</h2>
                  <p className="text-sm text-zinc-500">{user?.email}</p>
                </div>
              </div>
              <Badge tone="success">
                <Shield className="h-3.5 w-3.5 mr-1" /> Server-managed Groq Key
              </Badge>
            </Card>

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-6">
              {/* Model Selection */}
              <Card className="p-6 space-y-4">
                <div className="flex items-center gap-2">
                  <Cpu className="h-5 w-5 text-brand-600" />
                  <h2 className="text-base font-semibold text-zinc-900">Groq Model Selection</h2>
                </div>
                <Select
                  label="Preferred Model"
                  options={[
                    { label: "Use server default model", value: "" },
                    ...models.map((m) => ({
                      label: `${m.display_name}${m.is_default ? " (default)" : ""}`,
                      value: m.id,
                    })),
                  ]}
                  {...register("preferred_model")}
                />
                {activeModel && (
                  <div className="rounded-xl bg-zinc-50 border border-zinc-200 p-4 text-xs text-zinc-600 space-y-1">
                    <p className="font-semibold text-zinc-900">{activeModel.display_name}</p>
                    <p>{activeModel.description}</p>
                    <p className="font-mono text-zinc-500 pt-1">
                      Context Window: {activeModel.max_context_tokens.toLocaleString()} tokens · Max Output:{" "}
                      {activeModel.max_output_tokens.toLocaleString()} tokens · Temp:{" "}
                      {activeModel.preferred_temperature}
                    </p>
                  </div>
                )}
              </Card>

              {/* Default Preferences */}
              <Card className="p-6 space-y-4">
                <h2 className="text-base font-semibold text-zinc-900">Default Writing Preferences</h2>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <Input
                    label="Default Audience"
                    error={errors.default_audience?.message}
                    {...register("default_audience")}
                  />
                  <Input label="Default Tone" error={errors.default_tone?.message} {...register("default_tone")} />
                  <Input
                    label="Default Purpose"
                    error={errors.default_purpose?.message}
                    {...register("default_purpose")}
                  />
                  <Select
                    label="Default Complexity"
                    options={["Beginner", "Intermediate", "Advanced", "Expert"].map((v) => ({ label: v, value: v }))}
                    {...register("default_complexity")}
                  />
                </div>
                <Input
                  label="Default Word Count Target"
                  type="number"
                  min={400}
                  max={6000}
                  error={errors.default_word_count?.message}
                  {...register("default_word_count")}
                />
                <Textarea
                  label="Default Special Instructions"
                  rows={3}
                  placeholder="Optional standing rules applied to every new blog brief..."
                  error={errors.default_instructions?.message}
                  {...register("default_instructions")}
                />
              </Card>

              <div className="flex justify-end">
                <Button type="submit" size="lg" loading={isSubmitting} icon={<Save className="h-4 w-4" />}>
                  Save Preferences
                </Button>
              </div>
            </form>
          </div>
        )}
      </main>
    </div>
  );
}
