class AppUserModel {
  final String uid;
  final String name;
  final String email;
  final String role; // 'user' or 'admin'

  const AppUserModel({
    required this.uid,
    required this.name,
    required this.email,
    required this.role,
  });

  bool get isAdmin => role.toLowerCase() == 'admin';

  factory AppUserModel.fromJson(Map<String, dynamic> json) {
    return AppUserModel(
      uid: json['uid']?.toString() ?? '',
      name: json['name']?.toString() ?? 'RoadGuard User',
      email: json['email']?.toString() ?? '',
      role: json['role']?.toString() ?? 'user',
    );
  }

  Map<String, dynamic> toJson() => {
        'uid': uid,
        'name': name,
        'email': email,
        'role': role,
      };
}
