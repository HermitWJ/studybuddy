"""用户与设置模型。"""
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """自定义用户管理器，密码走 set_password（bcrypt）。"""

    def create_user(self, username: str, password: str | None = None, **extra) -> "User":
        if not username:
            raise ValueError("username 不能为空")
        user = self.model(username=username, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, username: str, password: str | None = None, **extra) -> "User":
        extra.setdefault("role", "admin")
        extra.setdefault("is_active", True)
        return self.create_user(username, password, **extra)


class User(AbstractBaseUser):
    """users 用户表：role / edu_level，密码哈希存于 password_hash 列。"""

    username = models.CharField("用户名", max_length=64, unique=True)
    password = models.CharField("密码哈希", max_length=128, db_column="password_hash")
    nickname = models.CharField("昵称", max_length=64, blank=True, default="")
    avatar = models.CharField("头像路径", max_length=255, blank=True, default="")
    major = models.CharField("专业", max_length=64, blank=True, default="")
    grade = models.CharField("年级", max_length=32, blank=True, default="")
    role = models.CharField(
        "角色",
        max_length=16,
        choices=[("student", "学生"), ("admin", "管理员")],
        default="student",
    )
    edu_level = models.CharField(
        "学段",
        max_length=16,
        choices=[("college", "大学"), ("high", "高中"), ("middle", "初中")],
        default="college",
    )
    is_active = models.BooleanField("启用", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS: list[str] = []
    objects = UserManager()

    class Meta:
        db_table = "users"
        verbose_name = "用户"
        verbose_name_plural = "用户"
        indexes = [models.Index(fields=["role"], name="idx_role")]

    def __str__(self) -> str:
        return self.username

    @property
    def is_staff(self) -> bool:
        """Django Admin 入口权限：管理员且启用。"""
        return self.role == "admin" and self.is_active

    @property
    def is_superuser(self) -> bool:
        """不建 Django 权限 M2M 表，超级管理员等价于 admin 角色。"""
        return self.role == "admin"

    def has_perm(self, perm, obj=None) -> bool:
        """模型级权限：管理员拥有后台公共内容维护权限。"""
        return self.is_active and self.role == "admin"

    def has_perms(self, perm_list, obj=None) -> bool:
        return self.is_active and self.role == "admin"

    def has_module_perms(self, app_label) -> bool:
        return self.is_active and self.role == "admin"


class UserSetting(models.Model):
    """user_setting 用户设置表：与 users 1:1。"""

    user = models.OneToOneField(
        "users.User", on_delete=models.PROTECT, related_name="+", db_column="user_id",
    )
    weekly_goal_min = models.PositiveIntegerField("每周目标分钟", default=600)
    remind_time = models.TimeField("每日提醒时间", null=True, blank=True)
    notify_enabled = models.BooleanField("开启浏览器提醒", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_setting"
        verbose_name = "用户设置"
        verbose_name_plural = "用户设置"

    def __str__(self) -> str:
        return f"user_setting#{self.user_id}"
