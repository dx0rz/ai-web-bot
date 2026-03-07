const I18N_MESSAGES = {
  ar: {
    login_title: "تسجيل دخول آمن",
    login_subtitle: "ادخل إلى مساعدك الذكي بسرعة وأمان",
    register_title: "إنشاء حساب جديد",
    register_subtitle: "الدخول متاح بكود دعوة فقط",
    email_label: "البريد الإلكتروني",
    email_placeholder: "you@example.com",
    password_label: "كلمة المرور",
    password_placeholder: "••••••••",
    username_label: "اسم المستخدم",
    username_placeholder: "اسم المستخدم",
    invite_label: "كود الدعوة",
    invite_placeholder: "INVITE-2026",
    login_btn: "دخول",
    register_btn: "تسجيل",
    logout_btn: "تسجيل خروج",
    login_footer: 'ليس لديك حساب؟ <a href="/register">إنشاء حساب بكود دعوة</a>',
    register_footer: 'لديك حساب؟ <a href="/">تسجيل الدخول</a>',
    admin_panel_link: "لوحة الأدمن",
    assistant_tagline: "مساعد ذكي خاص وآمن",
    menu_btn: "القائمة",
    upload_label: "رفع صور / ملفات / PDF",
    no_file_selected: "لم يتم اختيار ملفات",
    selected_files: "تم اختيار {count} ملف",
    chat_placeholder: "اكتب رسالتك هنا...",
    send_btn: "إرسال",
    admin_title: "لوحة تحكم الأدمن",
    admin_subtitle: "إدارة المستخدمين، الدعوات، والقيود من مكان واحد",
    chat_link: "الشات",
    users_mgmt: "إدارة المستخدمين",
    user_col: "المستخدم",
    role_col: "الدور",
    status_col: "الحالة",
    actions_col: "إجراءات",
    invites_title: "أكواد الدعوة",
    invite_custom_placeholder: "اكتب كود مخصص (اختياري)",
    max_uses_placeholder: "عدد الاستخدامات",
    expires_placeholder: "أيام الانتهاء",
    create_invite_btn: "إنشاء كود",
    code_col: "الكود",
    usage_col: "الاستخدام",
    expires_col: "ينتهي",
    request_failed: "فشل الطلب",
    no_sessions: "لا توجد جلسة",
    you_role: "أنت",
    assistant_role: "المساعد",
    upload_in_progress: "جاري رفع الملفات...",
    upload_failed: "فشل رفع الملفات",
    upload_done: "تم رفع {count} ملف",
    image_uploaded_note: "[تم رفع صورة: {name}]",
    image_analysis_failed: "تعذر تحليل الصورة حالياً.",
    stream_error: "حدث خطأ أثناء البث",
    generic_error: "حدث خطأ",
    credits_label: "Credits: {used}/{limit}",
    user_active: "نشط",
    user_blocked: "محظور",
    block_btn: "حظر",
    unblock_btn: "إلغاء الحظر",
    save_btn: "حفظ",
    delete_btn: "حذف",
    toggle_btn: "تفعيل/تعطيل",
    invite_active: "نشط",
    invite_disabled: "معطل",
    confirm_delete_invite: "هل تريد حذف كود الدعوة نهائياً؟",
    confirm_delete_user: "هل تريد حذف هذا المستخدم وكل بياناته نهائياً؟",
    cannot_access_admin: "لا يمكنك الوصول إلى لوحة الأدمن",
    delete_user_btn: "حذف المستخدم",
    change_password_btn: "تغيير كلمة المرور",
    enter_new_password: "ادخل كلمة المرور الجديدة",
    confirm_new_password: "أعد إدخال كلمة المرور الجديدة",
    password_mismatch: "كلمتا المرور غير متطابقتين",
    password_updated: "تم تحديث كلمة المرور بنجاح",
    password_required: "يرجى إدخال كلمة المرور الجديدة مرتين",
    cancel_btn: "إلغاء",
  },
  en: {
    login_title: "Secure Sign In",
    login_subtitle: "Access your AI assistant quickly and securely",
    register_title: "Create New Account",
    register_subtitle: "Access is available by invitation code only",
    email_label: "Email",
    email_placeholder: "you@example.com",
    password_label: "Password",
    password_placeholder: "••••••••",
    username_label: "Username",
    username_placeholder: "Username",
    invite_label: "Invitation Code",
    invite_placeholder: "INVITE-2026",
    login_btn: "Sign In",
    register_btn: "Register",
    logout_btn: "Logout",
    login_footer:
      'Don\'t have an account? <a href="/register">Create one with invitation code</a>',
    register_footer: 'Already have an account? <a href="/">Sign In</a>',
    admin_panel_link: "Admin Panel",
    assistant_tagline: "Smart private AI assistant",
    menu_btn: "Menu",
    upload_label: "Upload Images / Files / PDF",
    no_file_selected: "No files selected",
    selected_files: "{count} files selected",
    chat_placeholder: "Type your message here...",
    send_btn: "Send",
    admin_title: "Admin Dashboard",
    admin_subtitle: "Manage users, invitations, and limits in one place",
    chat_link: "Chat",
    users_mgmt: "User Management",
    user_col: "User",
    role_col: "Role",
    status_col: "Status",
    actions_col: "Actions",
    invites_title: "Invitation Codes",
    invite_custom_placeholder: "Custom code (optional)",
    max_uses_placeholder: "Max uses",
    expires_placeholder: "Expires in days",
    create_invite_btn: "Create Code",
    code_col: "Code",
    usage_col: "Usage",
    expires_col: "Expires",
    request_failed: "Request failed",
    no_sessions: "No session yet",
    you_role: "You",
    assistant_role: "Assistant",
    upload_in_progress: "Uploading files...",
    upload_failed: "Upload failed",
    upload_done: "Uploaded {count} files",
    image_uploaded_note: "[Image uploaded: {name}]",
    image_analysis_failed: "Could not analyze image right now.",
    stream_error: "Streaming error",
    generic_error: "An error occurred",
    credits_label: "Credits: {used}/{limit}",
    user_active: "Active",
    user_blocked: "Blocked",
    block_btn: "Block",
    unblock_btn: "Unblock",
    save_btn: "Save",
    delete_btn: "Delete",
    toggle_btn: "Toggle",
    invite_active: "Active",
    invite_disabled: "Disabled",
    confirm_delete_invite: "Delete this invitation code permanently?",
    confirm_delete_user: "Delete this user and all related data permanently?",
    cannot_access_admin: "You cannot access admin panel",
    delete_user_btn: "Delete User",
    change_password_btn: "Change Password",
    enter_new_password: "Enter the new password",
    confirm_new_password: "Re-enter the new password",
    password_mismatch: "Passwords do not match",
    password_updated: "Password updated successfully",
    password_required: "Please enter the new password in both fields",
    cancel_btn: "Cancel",
  },
};

(function initI18n() {
  const fallback = "ar";
  let current = localStorage.getItem("app_lang") || fallback;
  if (!I18N_MESSAGES[current]) {
    current = fallback;
  }

  function template(text, params = {}) {
    return String(text).replace(/\{(\w+)\}/g, (_, key) =>
      (params[key] ?? "").toString(),
    );
  }

  function t(key, params = {}) {
    const message =
      I18N_MESSAGES[current]?.[key] ?? I18N_MESSAGES[fallback]?.[key] ?? key;
    return template(message, params);
  }

  function apply() {
    const dir = current === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = current;
    document.documentElement.dir = dir;

    document.querySelectorAll("[data-i18n]").forEach((node) => {
      const key = node.getAttribute("data-i18n");
      node.textContent = t(key);
    });

    document.querySelectorAll("[data-i18n-html]").forEach((node) => {
      const key = node.getAttribute("data-i18n-html");
      node.innerHTML = t(key);
    });

    document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
      const key = node.getAttribute("data-i18n-placeholder");
      node.setAttribute("placeholder", t(key));
    });

    document.querySelectorAll("[data-lang-toggle]").forEach((button) => {
      button.textContent = current === "ar" ? "EN" : "AR";
    });
  }

  function setLanguage(next) {
    if (!I18N_MESSAGES[next]) {
      return;
    }
    current = next;
    localStorage.setItem("app_lang", current);
    apply();
  }

  window.appI18n = {
    t,
    getLanguage: () => current,
    setLanguage,
    apply,
  };

  document.addEventListener("click", (event) => {
    const target = event.target.closest("[data-lang-toggle]");
    if (!target) {
      return;
    }
    setLanguage(current === "ar" ? "en" : "ar");
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", apply, { once: true });
  } else {
    apply();
  }
})();
