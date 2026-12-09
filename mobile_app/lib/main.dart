import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:livekit_client/livekit_client.dart' as lk;
import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

const String kLiveKitUrl = 'wss://educational-platform-9f8clzva.livekit.cloud';

/// Backend endpoint that creates a brand new student account.
/// Change this if your backend uses a different path.
const String kRegisterStudentPath = '/students/register';

/// Backend address. Web/desktop use localhost, Android emulator uses 10.0.2.2.
/// For a REAL phone, replace with your computer's LAN IP, e.g. 'http://192.168.1.10:8000'
String get kApiBase {
  if (kIsWeb) return 'http://localhost:8000';
  if (defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8000';
  return 'http://localhost:8000';
}

void main() {
  runApp(const EducationalApp());
}

class EducationalApp extends StatelessWidget {
  const EducationalApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'BLUEGUM ONLINE PLATFORM',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.blue),
        useMaterial3: true,
      ),
      home: const LoginScreen(),
    );
  }
}

// --- LOGO ---
class BluegumLogo extends StatelessWidget {
  final double size;
  const BluegumLogo({super.key, this.size = 100});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: size,
      height: size,
      child: CustomPaint(painter: _BluegumLogoPainter()),
    );
  }
}

class _BluegumLogoPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 512, size.height / 512);
    const full = Rect.fromLTWH(0, 0, 512, 512);
    final bgPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF42A5F5), Color(0xFF1565C0)],
      ).createShader(full);
    canvas.drawRRect(RRect.fromRectAndRadius(full, const Radius.circular(112)), bgPaint);
    canvas.save();
    canvas.translate(256, 276);
    canvas.rotate(12 * math.pi / 180);
    canvas.translate(-256, -276);
    final leafPath = Path()
      ..moveTo(256, 276)
      ..cubicTo(196, 226, 196, 146, 256, 84)
      ..cubicTo(316, 146, 316, 226, 256, 276)
      ..close();
    final leafPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [Color(0xFFB9F6CA), Color(0xFF4DD0E1)],
      ).createShader(const Rect.fromLTWH(196, 84, 120, 192));
    canvas.drawPath(leafPath, leafPaint);
    final ribPaint = Paint()
      ..color = const Color(0x8C1976D2)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 6
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(256, 268), const Offset(256, 120), ribPaint);
    canvas.restore();
    final basePath = Path()
      ..moveTo(256, 412)
      ..cubicTo(216, 378, 146, 370, 90, 386)
      ..lineTo(90, 372)
      ..cubicTo(146, 356, 216, 364, 256, 398)
      ..cubicTo(296, 364, 366, 356, 422, 372)
      ..lineTo(422, 386)
      ..cubicTo(366, 370, 296, 378, 256, 412)
      ..close();
    canvas.drawPath(basePath, Paint()..color = const Color(0xFF90CAF9));
    final leftPage = Path()
      ..moveTo(256, 398)
      ..cubicTo(220, 364, 150, 356, 100, 370)
      ..lineTo(100, 254)
      ..cubicTo(150, 240, 220, 248, 256, 280)
      ..close();
    canvas.drawPath(leftPage, Paint()..color = Colors.white);
    final rightPage = Path()
      ..moveTo(256, 398)
      ..cubicTo(292, 364, 362, 356, 412, 370)
      ..lineTo(412, 254)
      ..cubicTo(362, 240, 292, 248, 256, 280)
      ..close();
    canvas.drawPath(rightPage, Paint()..color = const Color(0xFFE3F2FD));
    final spinePaint = Paint()
      ..color = const Color(0x591976D2)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(256, 280), const Offset(256, 398), spinePaint);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

// --- LOGOUT HELPER ---
Future<void> confirmAndLogout(BuildContext context) async {
  final bool? confirmed = await showDialog<bool>(
    context: context,
    builder: (dialogCtx) => AlertDialog(
      title: const Text('Log out'),
      content: const Text('Are you sure you want to log out?'),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(dialogCtx, false), child: const Text('Cancel')),
        ElevatedButton(
            onPressed: () => Navigator.pop(dialogCtx, true), child: const Text('Log out')),
      ],
    ),
  );
  if (confirmed == true && context.mounted) {
    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute(builder: (context) => const LoginScreen()),
      (route) => false,
    );
  }
}

// --- LOGIN ---
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _identifierController = TextEditingController();
  final _passwordController = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _identifierController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    setState(() => _isLoading = true);
    final identifier = _identifierController.text.trim();
    final password = _passwordController.text.trim();
    final isEmail = identifier.contains('@');
    final endpoint = isEmail ? '/login' : '/login/student';
    final url = Uri.parse('$kApiBase$endpoint');

    try {
      final response = await http.post(
        url,
        headers: {"Content-Type": "application/json"},
        body: jsonEncode(isEmail
            ? {"email": identifier, "password": password}
            : {"student_number": identifier, "password": password}),
      );
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (mounted) {
          Navigator.pushReplacement(
            context,
            MaterialPageRoute(
              builder: (context) => data['role'] == 'teacher'
                  ? TeacherDashboard(token: data['access_token'])
                  : StudentDashboard(token: data['access_token']),
            ),
          );
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(content: Text('${jsonDecode(response.body)['detail']}')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error.')));
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            children: [
              const BluegumLogo(size: 100),
              const SizedBox(height: 20),
              const Text('BLUEGUM ONLINE PLATFORM',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
              const SizedBox(height: 40),
              TextField(
                  controller: _identifierController,
                  decoration: const InputDecoration(
                      labelText: 'Email or Student Number',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.person))),
              const SizedBox(height: 16),
              TextField(
                  controller: _passwordController,
                  obscureText: true,
                  decoration: const InputDecoration(
                      labelText: 'Password',
                      border: OutlineInputBorder(),
                      prefixIcon: Icon(Icons.lock))),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _isLoading ? null : _login,
                style: ElevatedButton.styleFrom(
                    padding: const EdgeInsets.symmetric(vertical: 16),
                    backgroundColor: Colors.blue,
                    foregroundColor: Colors.white),
                child: _isLoading
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text('LOGIN', style: TextStyle(fontWeight: FontWeight.bold)),
              ),
              const SizedBox(height: 12),
              TextButton(
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (context) => const TeacherSignupScreen())),
                child: const Text('New teacher? Register here'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// --- NEW TEACHER SIGN-UP ---
class TeacherSignupScreen extends StatefulWidget {
  const TeacherSignupScreen({super.key});
  @override
  State<TeacherSignupScreen> createState() => _TeacherSignupScreenState();
}

class _TeacherSignupScreenState extends State<TeacherSignupScreen> {
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _phone = TextEditingController();
  final _nrc = TextEditingController();
  final _school = TextEditingController();
  final _tcz = TextEditingController();
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    for (final c in [_name, _email, _phone, _nrc, _school, _tcz, _password, _confirm]) {
      c.dispose();
    }
    super.dispose();
  }

  void _snack(String message) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
    }
  }

  Future<void> _submit() async {
    if ([_name, _email, _phone, _nrc, _school, _tcz, _password]
        .any((c) => c.text.trim().isEmpty)) {
      _snack('Please fill in all the fields.');
      return;
    }
    if (!_email.text.contains('@')) {
      _snack('Enter a valid email address.');
      return;
    }
    if (_password.text.length < 6) {
      _snack('Password must be at least 6 characters.');
      return;
    }
    if (_password.text != _confirm.text) {
      _snack('Passwords do not match.');
      return;
    }

    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase/register/teacher'),
        headers: {"Content-Type": "application/json"},
        body: jsonEncode({
          "full_name": _name.text.trim(),
          "email": _email.text.trim(),
          "phone_number": _phone.text.trim(),
          "nrc_number": _nrc.text.trim(),
          "school_name": _school.text.trim(),
          "teaching_certificate_number": _tcz.text.trim(),
          "password": _password.text,
        }),
      );
      if (response.statusCode == 200 || response.statusCode == 201) {
        if (!mounted) return;
        // Log the new teacher in automatically with the details just entered
        try {
          final loginResponse = await http.post(
            Uri.parse('$kApiBase/login'),
            headers: {"Content-Type": "application/json"},
            body: jsonEncode({"email": _email.text.trim(), "password": _password.text}),
          );
          if (!mounted) return;
          if (loginResponse.statusCode == 200) {
            final loginData = jsonDecode(loginResponse.body);
            Navigator.pushAndRemoveUntil(
              context,
              MaterialPageRoute(
                  builder: (context) => TeacherDashboard(token: loginData['access_token'])),
              (route) => false,
            );
            return;
          }
        } catch (_) {}
        if (!mounted) return;
        _snack('Registration successful. Please log in.');
        Navigator.pop(context);
      } else {
        String detail = 'Registration failed (${response.statusCode}).';
        try {
          final body = jsonDecode(response.body);
          if (body is Map && body['detail'] is String) detail = body['detail'];
        } catch (_) {}
        _snack(detail);
      }
    } catch (e) {
      _snack('Connection error.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Widget _field(TextEditingController c, String label, IconData icon,
      {bool obscure = false, TextInputType? type}) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: TextField(
        controller: c,
        obscureText: obscure,
        keyboardType: type,
        decoration: InputDecoration(
            labelText: label, border: const OutlineInputBorder(), prefixIcon: Icon(icon)),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Teacher Registration'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            _field(_name, 'Full Name', Icons.person),
            _field(_email, 'Email', Icons.email, type: TextInputType.emailAddress),
            _field(_phone, 'Phone Number', Icons.phone, type: TextInputType.phone),
            _field(_nrc, 'NRC Number', Icons.badge),
            _field(_school, 'School Where You Teach', Icons.school),
            _field(_tcz, 'TCZ Number', Icons.verified_user),
            _field(_password, 'Password', Icons.lock, obscure: true),
            _field(_confirm, 'Confirm Password', Icons.lock_outline, obscure: true),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: _isLoading ? null : _submit,
              style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(50)),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('REGISTER',
                      style: TextStyle(fontWeight: FontWeight.bold)),
            ),
          ],
        ),
      ),
    );
  }
}

// --- TEACHER DASHBOARD ---
class TeacherDashboard extends StatelessWidget {
  final String token;
  const TeacherDashboard({super.key, required this.token});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Teacher Dashboard'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white,
          actions: [
            IconButton(
              icon: const Icon(Icons.logout),
              tooltip: 'Log out',
              onPressed: () => confirmAndLogout(context),
            ),
          ]),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.dashboard, size: 80, color: Colors.blue),
            const SizedBox(height: 20),
            const Text('Welcome, Teacher!',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
            const SizedBox(height: 40),
            ElevatedButton.icon(
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (context) => CreateClassScreen(token: token))),
                icon: const Icon(Icons.add),
                label: const Text('Create New Class')),
            const SizedBox(height: 20),
            ElevatedButton.icon(
                onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => RegisterStudentScreen(token: token))),
                style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.green, foregroundColor: Colors.white),
                icon: const Icon(Icons.person_add_alt_1),
                label: const Text('Register New Student')),
            const SizedBox(height: 20),
            ElevatedButton.icon(
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (context) => MyClassesScreen(token: token))),
                icon: const Icon(Icons.list),
                label: const Text('View My Classes')),
          ],
        ),
      ),
    );
  }
}

// --- REGISTER NEW STUDENT ---
class RegisterStudentScreen extends StatefulWidget {
  final String token;
  const RegisterStudentScreen({super.key, required this.token});
  @override
  State<RegisterStudentScreen> createState() => _RegisterStudentScreenState();
}

class _RegisterStudentScreenState extends State<RegisterStudentScreen> {
  final _nameController = TextEditingController();
  final _phoneController = TextEditingController();
  String? _gender;
  bool _isLoading = false;

  @override
  void dispose() {
    _nameController.dispose();
    _phoneController.dispose();
    super.dispose();
  }

  void _snack(String message) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
    }
  }

  Future<void> _register() async {
    final name = _nameController.text.trim();
    final phone = _phoneController.text.trim();
    if (name.isEmpty || _gender == null || phone.isEmpty) {
      _snack('Please enter the name, gender and phone number.');
      return;
    }

    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase$kRegisterStudentPath'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"full_name": name, "gender": _gender, "phone": phone}),
      );

      if (response.statusCode == 200 || response.statusCode == 201) {
        final data = jsonDecode(response.body);
        final studentNumber = '${data['student_number'] ?? ''}';
        final tempPassword =
            '${data['temporary_password'] ?? data['temp_password'] ?? data['password'] ?? ''}';
        if (!mounted) return;
        _nameController.clear();
        _phoneController.clear();
        setState(() => _gender = null);
        _showCredentials(name, studentNumber, tempPassword);
      } else {
        String detail = 'Could not register student (${response.statusCode}).';
        try {
          final body = jsonDecode(response.body);
          if (body is Map && body['detail'] != null) detail = '${body['detail']}';
        } catch (_) {}
        _snack(detail);
      }
    } catch (e) {
      _snack('Connection error.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  void _showCredentials(String name, String studentNumber, String tempPassword) {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (dialogCtx) => AlertDialog(
        title: const Text('✅ Student Registered'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(name, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 16),
            const Text('Student Number (permanent):'),
            Row(
              children: [
                Expanded(
                  child: SelectableText(studentNumber,
                      style: const TextStyle(
                          fontSize: 20, fontWeight: FontWeight.bold, color: Colors.blue)),
                ),
                IconButton(
                  icon: const Icon(Icons.copy),
                  onPressed: () => Clipboard.setData(ClipboardData(text: studentNumber)),
                ),
              ],
            ),
            const SizedBox(height: 8),
            const Text('Temporary Password:'),
            Row(
              children: [
                Expanded(
                  child: SelectableText(tempPassword,
                      style: const TextStyle(
                          fontSize: 20, fontWeight: FontWeight.bold, color: Colors.red)),
                ),
                IconButton(
                  icon: const Icon(Icons.copy),
                  onPressed: () => Clipboard.setData(ClipboardData(text: tempPassword)),
                ),
              ],
            ),
            const SizedBox(height: 12),
            const Text('Write these down and give them to the student.',
                style: TextStyle(fontStyle: FontStyle.italic)),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogCtx), child: const Text('DONE')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Register New Student'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            TextField(
                controller: _nameController,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(
                    labelText: 'Full Name',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.person))),
            const SizedBox(height: 16),
            DropdownButtonFormField<String>(
              value: _gender,
              decoration: const InputDecoration(
                  labelText: 'Gender',
                  border: OutlineInputBorder(),
                  prefixIcon: Icon(Icons.wc)),
              items: const [
                DropdownMenuItem(value: 'Male', child: Text('Male')),
                DropdownMenuItem(value: 'Female', child: Text('Female')),
              ],
              onChanged: (v) => setState(() => _gender = v),
            ),
            const SizedBox(height: 16),
            TextField(
                controller: _phoneController,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(
                    labelText: 'Phone Number',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.phone))),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _isLoading ? null : _register,
              style: ElevatedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  backgroundColor: Colors.green,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(50)),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('REGISTER STUDENT',
                      style: TextStyle(fontWeight: FontWeight.bold)),
            ),
          ],
        ),
      ),
    );
  }
}

// --- CREATE CLASS ---
class CreateClassScreen extends StatefulWidget {
  final String token;
  const CreateClassScreen({super.key, required this.token});
  @override
  State<CreateClassScreen> createState() => _CreateClassScreenState();
}

class _CreateClassScreenState extends State<CreateClassScreen> {
  final _name = TextEditingController();
  final _subject = TextEditingController();
  final _grade = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _name.dispose();
    _subject.dispose();
    _grade.dispose();
    super.dispose();
  }

  Future<void> _createClass() async {
    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase/classes/create'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({
          "name": _name.text.trim(),
          "subject": _subject.text.trim(),
          "grade": _grade.text.trim()
        }),
      );
      if (response.statusCode == 200) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
              content: Text('Class Created! Code: ${jsonDecode(response.body)['class_code']}')));
          Navigator.pop(context);
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Could not create class.')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error.')));
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Create New Class'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            TextField(
                controller: _name,
                decoration: const InputDecoration(
                    labelText: 'Class Name', border: OutlineInputBorder())),
            const SizedBox(height: 16),
            TextField(
                controller: _subject,
                decoration: const InputDecoration(
                    labelText: 'Subject', border: OutlineInputBorder())),
            const SizedBox(height: 16),
            TextField(
                controller: _grade,
                decoration: const InputDecoration(
                    labelText: 'Grade', border: OutlineInputBorder())),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _isLoading ? null : _createClass,
              style: ElevatedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('CREATE CLASS'),
            ),
          ],
        ),
      ),
    );
  }
}

// --- TEACHER CLASS LIST ---
class MyClassesScreen extends StatefulWidget {
  final String token;
  const MyClassesScreen({super.key, required this.token});
  @override
  State<MyClassesScreen> createState() => _MyClassesScreenState();
}

class _MyClassesScreenState extends State<MyClassesScreen> {
  List<dynamic> _classes = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchClasses();
  }

  Future<void> _fetchClasses() async {
    try {
      final response = await http.get(Uri.parse('$kApiBase/teacher/my-classes'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _classes = jsonDecode(response.body)['classes'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('My Classes'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _classes.isEmpty
              ? const Center(child: Text('No classes found.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _classes.length,
                  itemBuilder: (context, index) {
                    final cls = _classes[index];
                    return Card(
                      margin: const EdgeInsets.only(bottom: 12),
                      child: ListTile(
                        leading: const Icon(Icons.class_, color: Colors.blue, size: 40),
                        title: Text(cls['name'],
                            style: const TextStyle(fontWeight: FontWeight.bold)),
                        subtitle: Text('Subject: ${cls['subject']} | Code: ${cls['class_code']}'),
                        onTap: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                                builder: (context) => TeacherClassDetailsScreen(
                                    token: widget.token,
                                    classId: cls['id'],
                                    className: cls['name'],
                                    classCode: cls['class_code']))),
                      ),
                    );
                  },
                ),
    );
  }
}

// --- TEACHER CLASS DETAILS ---
class TeacherClassDetailsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  final String classCode;

  const TeacherClassDetailsScreen(
      {super.key,
      required this.token,
      required this.classId,
      required this.className,
      required this.classCode});
  @override
  State<TeacherClassDetailsScreen> createState() => _TeacherClassDetailsScreenState();
}

class _TeacherClassDetailsScreenState extends State<TeacherClassDetailsScreen> {
  List<dynamic> _students = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchRegister();
  }

  Future<void> _fetchRegister() async {
    try {
      final response = await http.get(
          Uri.parse('$kApiBase/classes/${widget.classId}/register'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _students = jsonDecode(response.body)['students'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _joinTeacherRoom(String liveCode) async {
    try {
      final tokenResponse = await http.post(
        Uri.parse('$kApiBase/live/join-room'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"live_code": liveCode}),
      );
      if (!mounted) return;
      if (tokenResponse.statusCode == 200) {
        final tokenData = jsonDecode(tokenResponse.body);
        Navigator.push(
          context,
          MaterialPageRoute(
            builder: (context) => LiveAudioRoom(
              token: tokenData['token'],
              roomName: tokenData['room_name'],
              identity: tokenData['identity'],
              isTeacher: true,
            ),
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not join room (${tokenResponse.statusCode}).')));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error')));
      }
    }
  }

  Future<void> _startLiveClass() async {
    final topicController = TextEditingController();
    final String? topicTitle = await showDialog<String>(
      context: context,
      builder: (dialogCtx) => AlertDialog(
        title: const Text('Start Live Class'),
        content: TextField(
            controller: topicController,
            decoration: const InputDecoration(labelText: 'Enter Topic')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogCtx), child: const Text('Cancel')),
          ElevatedButton(
              onPressed: () => Navigator.pop(dialogCtx, topicController.text.trim()),
              child: const Text('Start')),
        ],
      ),
    );

    if (topicTitle == null || topicTitle.isEmpty) return;

    try {
      final request = http.MultipartRequest(
          'POST', Uri.parse('$kApiBase/classes/${widget.classId}/topics'));
      request.headers['Authorization'] = 'Bearer ${widget.token}';
      request.fields['title'] = topicTitle;
      request.fields['notes_content'] = 'Live session notes';
      final streamedResponse = await request.send();
      final topicResponse = await http.Response.fromStream(streamedResponse);

      if (topicResponse.statusCode != 200) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Failed to create topic')));
        }
        return;
      }

      final int topicId = jsonDecode(topicResponse.body)['id'];

      final liveResponse = await http.post(
        Uri.parse('$kApiBase/classes/${widget.classId}/start-live'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"topic_id": topicId}),
      );
      if (liveResponse.statusCode == 200) {
        final liveCode = jsonDecode(liveResponse.body)['live_code'].toString();
        if (!mounted) return;
        showDialog(
          context: context,
          barrierDismissible: false,
          builder: (dialogCtx) => AlertDialog(
            title: const Text('🔴 LIVE NOW'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('Share this Live Code:'),
                const SizedBox(height: 20),
                SelectableText(liveCode,
                    style: const TextStyle(
                        fontSize: 32, fontWeight: FontWeight.bold, color: Colors.red)),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () {
                  Navigator.pop(dialogCtx);
                  _joinTeacherRoom(liveCode);
                },
                child: const Text('JOIN AUDIO ROOM'),
              ),
            ],
          ),
        );
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(content: Text('Could not start live class (${liveResponse.statusCode}).')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Connection error')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.className),
        backgroundColor: Colors.blue,
        foregroundColor: Colors.white,
        actions: [
          IconButton(
            icon: const Icon(Icons.person_add),
            onPressed: () {
              final c = TextEditingController();
              showDialog(
                context: context,
                builder: (dialogCtx) => AlertDialog(
                  title: const Text('Add Student'),
                  content: TextField(
                      controller: c,
                      decoration: const InputDecoration(labelText: 'Student Number')),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(dialogCtx),
                        child: const Text('Cancel')),
                    TextButton(
                      onPressed: () async {
                        final studentNumber = c.text.trim();
                        Navigator.pop(dialogCtx);
                        try {
                          final res = await http.post(
                            Uri.parse(
                                '$kApiBase/classes/${widget.classId}/add-existing-student'),
                            headers: {
                              "Content-Type": "application/json",
                              "Authorization": "Bearer ${widget.token}"
                            },
                            body: jsonEncode({"student_number": studentNumber}),
                          );
                          if (res.statusCode == 200) {
                            _fetchRegister();
                            if (mounted) {
                              final added = jsonDecode(res.body);
                              ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                                  content: Text('${added['full_name']} added to the class.')));
                            }
                          } else if (mounted) {
                            String detail = 'Could not add student (${res.statusCode}).';
                            try {
                              final body = jsonDecode(res.body);
                              if (body is Map && body['detail'] is String) detail = body['detail'];
                            } catch (_) {}
                            ScaffoldMessenger.of(context)
                                .showSnackBar(SnackBar(content: Text(detail)));
                          }
                        } catch (e) {
                          if (mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Connection error')));
                          }
                        }
                      },
                      child: const Text('Add'),
                    ),
                  ],
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.upload_file),
            onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(
                    builder: (context) => UploadNotesScreen(
                        token: widget.token,
                        classId: widget.classId,
                        className: widget.className))),
          ),
        ],
      ),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(20),
            color: Colors.blue.shade50,
            child: Column(
              children: [
                const Text('Class Code',
                    style: TextStyle(color: Colors.blue, fontWeight: FontWeight.bold)),
                Text(widget.classCode,
                    style: const TextStyle(fontSize: 28, fontWeight: FontWeight.bold)),
              ],
            ),
          ),
          const Padding(
              padding: EdgeInsets.all(16.0),
              child: Text('Student Register',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold))),
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : _students.isEmpty
                    ? const Center(child: Text('No students enrolled yet.'))
                    : ListView.builder(
                        itemCount: _students.length,
                        itemBuilder: (context, index) {
                          final student = _students[index];
                          final name = '${student['full_name']}';
                          return ListTile(
                            leading: CircleAvatar(
                                child: Text(name.isEmpty ? '?' : name[0].toUpperCase())),
                            title: Text(name),
                            subtitle: Text('${student['student_number']}'),
                          );
                        },
                      ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _startLiveClass,
        backgroundColor: Colors.red,
        icon: const Icon(Icons.mic, color: Colors.white),
        label: const Text('START LIVE CLASS', style: TextStyle(color: Colors.white)),
      ),
    );
  }
}

// --- UPLOAD NOTES ---
class UploadNotesScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  const UploadNotesScreen(
      {super.key, required this.token, required this.classId, required this.className});

  @override
  State<UploadNotesScreen> createState() => _UploadNotesScreenState();
}

class _UploadNotesScreenState extends State<UploadNotesScreen> {
  final _titleController = TextEditingController();
  final _notesController = TextEditingController();
  PlatformFile? _pickedFile;
  bool _isLoading = false;

  @override
  void dispose() {
    _titleController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _pickFile() async {
    final FilePickerResult? result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'doc', 'docx'],
      withData: true,
    );
    if (result != null) setState(() => _pickedFile = result.files.first);
  }

  Future<void> _uploadNotes() async {
    if (_titleController.text.isEmpty) return;
    setState(() => _isLoading = true);

    final request = http.MultipartRequest(
        'POST', Uri.parse('$kApiBase/classes/${widget.classId}/topics'));
    request.headers['Authorization'] = 'Bearer ${widget.token}';
    request.fields['title'] = _titleController.text.trim();
    request.fields['notes_content'] = _notesController.text.trim();

    if (_pickedFile != null && _pickedFile!.bytes != null) {
      request.files.add(http.MultipartFile.fromBytes('file', _pickedFile!.bytes!,
          filename: _pickedFile!.name));
    }

    try {
      final response = await request.send();
      if (response.statusCode == 200) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Saved!')));
          Navigator.pop(context);
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Failed.')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Error.')));
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Upload Notes'),
          backgroundColor: Colors.blue,
          foregroundColor: Colors.white),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          children: [
            TextField(
                controller: _titleController,
                decoration: const InputDecoration(
                    labelText: 'Topic Title', border: OutlineInputBorder())),
            const SizedBox(height: 16),
            Row(
              children: [
                ElevatedButton.icon(
                    onPressed: _pickFile,
                    icon: const Icon(Icons.attach_file),
                    label: const Text('Attach PDF/Word')),
                if (_pickedFile != null)
                  Expanded(child: Text(_pickedFile!.name, overflow: TextOverflow.ellipsis)),
              ],
            ),
            const SizedBox(height: 16),
            Expanded(
                child: TextField(
                    controller: _notesController,
                    maxLines: null,
                    expands: true,
                    textAlignVertical: TextAlignVertical.top,
                    decoration: const InputDecoration(
                        labelText: 'Notes Content', border: OutlineInputBorder()))),
            const SizedBox(height: 20),
            ElevatedButton(
              onPressed: _isLoading ? null : _uploadNotes,
              style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white,
                  minimumSize: const Size.fromHeight(50)),
              child: _isLoading
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('SAVE TOPIC'),
            ),
          ],
        ),
      ),
    );
  }
}

// --- STUDENT DASHBOARD ---
class StudentDashboard extends StatefulWidget {
  final String token;
  const StudentDashboard({super.key, required this.token});
  @override
  State<StudentDashboard> createState() => _StudentDashboardState();
}

class _StudentDashboardState extends State<StudentDashboard> {
  List<dynamic> _classes = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchClasses();
  }

  Future<void> _fetchClasses() async {
    try {
      final response = await http.get(Uri.parse('$kApiBase/student/my-classes'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _classes = jsonDecode(response.body)['classes'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Student Dashboard'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white,
          actions: [
            IconButton(
              icon: const Icon(Icons.logout),
              tooltip: 'Log out',
              onPressed: () => confirmAndLogout(context),
            ),
          ]),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _classes.isEmpty
              ? const Center(child: Text('No classes found.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _classes.length,
                  itemBuilder: (context, index) {
                    final cls = _classes[index];
                    return Card(
                      child: ListTile(
                        leading: const Icon(Icons.book, color: Colors.green),
                        title: Text(cls['name']),
                        onTap: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                                builder: (context) => StudentClassDetailsScreen(
                                    token: widget.token,
                                    classId: cls['id'],
                                    className: cls['name']))),
                      ),
                    );
                  },
                ),
    );
  }
}

// --- STUDENT CLASS DETAILS ---
class StudentClassDetailsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  const StudentClassDetailsScreen(
      {super.key, required this.token, required this.classId, required this.className});
  @override
  State<StudentClassDetailsScreen> createState() => _StudentClassDetailsScreenState();
}

class _StudentClassDetailsScreenState extends State<StudentClassDetailsScreen> {
  final _codeController = TextEditingController();
  bool _isJoining = false;

  @override
  void dispose() {
    _codeController.dispose();
    super.dispose();
  }

  Future<void> _joinLiveClass() async {
    final code = _codeController.text.trim();
    if (code.isEmpty) return;

    setState(() => _isJoining = true);
    try {
      final response = await http.post(
        Uri.parse('$kApiBase/live/join-room'),
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}"
        },
        body: jsonEncode({"live_code": code}),
      );
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (mounted) {
          Navigator.push(
            context,
            MaterialPageRoute(
              builder: (context) => LiveAudioRoom(
                token: data['token'],
                roomName: data['room_name'],
                identity: data['identity'],
                isTeacher: false,
              ),
            ),
          );
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('Invalid Live Code.')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Error.')));
      }
    } finally {
      if (mounted) setState(() => _isJoining = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: Text(widget.className),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            children: [
              const Icon(Icons.live_tv, size: 80, color: Colors.green),
              const SizedBox(height: 20),
              const Text('Join Live Class',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
              const SizedBox(height: 20),
              TextField(
                  controller: _codeController,
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                  decoration: const InputDecoration(
                      hintText: 'LIVE-1234', border: OutlineInputBorder())),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _isJoining ? null : _joinLiveClass,
                style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.green,
                    foregroundColor: Colors.white,
                    minimumSize: const Size.fromHeight(50)),
                child: _isJoining
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text('JOIN NOW', style: TextStyle(fontWeight: FontWeight.bold)),
              ),
              const SizedBox(height: 20),
              OutlinedButton.icon(
                onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (context) => StudentTopicsScreen(
                            token: widget.token,
                            classId: widget.classId,
                            className: widget.className))),
                icon: const Icon(Icons.book, color: Colors.green),
                label: const Text('View Notes & Topics',
                    style: TextStyle(color: Colors.green)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// --- STUDENT TOPICS LIST ---
class StudentTopicsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  const StudentTopicsScreen(
      {super.key, required this.token, required this.classId, required this.className});
  @override
  State<StudentTopicsScreen> createState() => _StudentTopicsScreenState();
}

class _StudentTopicsScreenState extends State<StudentTopicsScreen> {
  List<dynamic> _topics = [];
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _fetchTopics();
  }

  Future<void> _fetchTopics() async {
    try {
      final response = await http.get(
          Uri.parse('$kApiBase/student/classes/${widget.classId}/topics'),
          headers: {"Authorization": "Bearer ${widget.token}"});
      if (!mounted) return;
      if (response.statusCode == 200) {
        setState(() {
          _topics = jsonDecode(response.body)['topics'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Notes & Topics'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _topics.isEmpty
              ? const Center(child: Text('No topics yet.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _topics.length,
                  itemBuilder: (context, index) {
                    final topic = _topics[index];
                    return Card(
                      child: ListTile(
                        leading: const Icon(Icons.article, color: Colors.green),
                        title: Text(topic['title']),
                        onTap: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                                builder: (context) => TopicNotesScreen(
                                    title: topic['title'],
                                    notes: topic['notes_content'] ?? 'No notes.',
                                    filePath: topic['file_path']))),
                      ),
                    );
                  },
                ),
    );
  }
}

// --- STUDENT NOTES READER ---
class TopicNotesScreen extends StatelessWidget {
  final String title;
  final String notes;
  final String? filePath;
  const TopicNotesScreen({super.key, required this.title, required this.notes, this.filePath});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
          title: const Text('Class Notes'),
          backgroundColor: Colors.green,
          foregroundColor: Colors.white),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title,
                style: const TextStyle(
                    fontSize: 24, fontWeight: FontWeight.bold, color: Colors.green)),
            const Divider(height: 30),
            if (filePath != null) ...[
              ElevatedButton.icon(
                onPressed: () async {
                  final messenger = ScaffoldMessenger.of(context);
                  final url = Uri.parse('$kApiBase/uploads/${Uri.encodeComponent(filePath!.split('/').last)}');
                  if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
                    messenger.showSnackBar(SnackBar(content: Text('Could not open $url')));
                  }
                },
                icon: const Icon(Icons.picture_as_pdf),
                label: const Text('Download Attached PDF'),
                style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.red, foregroundColor: Colors.white),
              ),
              const SizedBox(height: 20),
            ],
            Text(notes, style: const TextStyle(fontSize: 16, height: 1.5)),
          ],
        ),
      ),
    );
  }
}

// --- LIVE AUDIO ROOM ---
class LiveAudioRoom extends StatefulWidget {
  final String token;
  final String roomName;
  final String identity;
  final bool isTeacher;
  const LiveAudioRoom(
      {super.key,
      required this.token,
      required this.roomName,
      required this.identity,
      required this.isTeacher});
  @override
  State<LiveAudioRoom> createState() => _LiveAudioRoomState();
}

class _LiveAudioRoomState extends State<LiveAudioRoom> {
  final lk.Room _room = lk.Room();
  lk.EventsListener<lk.RoomEvent>? _events;
  bool _isConnected = false;
  bool _isMuted = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _room.addListener(_onRoomUpdate);
    _events = _room.createListener()
      ..on<lk.RoomDisconnectedEvent>((_) {
        if (mounted) setState(() => _isConnected = false);
      });
    _connectToRoom();
  }

  void _onRoomUpdate() {
    if (mounted) setState(() {});
  }

  Future<void> _connectToRoom() async {
    try {
      await _room.connect(kLiveKitUrl, widget.token);

      // Browsers block audio until it is explicitly started.
      try {
        await _room.startAudio();
      } catch (_) {}

      // On phones, play through the loudspeaker.
      if (!kIsWeb) {
        try {
          await lk.Hardware.instance.setSpeakerphoneOn(true);
        } catch (_) {}
      }

      if (!mounted) return;
      setState(() => _isConnected = true);

      // Teacher starts with the microphone ON.
      if (widget.isTeacher) await _setMic(true);
    } catch (e) {
      if (mounted) setState(() => _error = 'Failed to connect: $e');
    }
  }

  Future<void> _setMic(bool enable) async {
    try {
      await _room.localParticipant?.setMicrophoneEnabled(enable);
      if (mounted) setState(() => _isMuted = !enable);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(
                'Microphone error: $e. Check microphone permission and that a mic is connected.')));
      }
    }
  }

  Future<void> _toggleMic() async {
    try {
      await _room.startAudio();
    } catch (_) {}
    await _setMic(_isMuted);
  }

  @override
  void dispose() {
    _events?.dispose();
    _room.removeListener(_onRoomUpdate);
    _room.disconnect();
    _room.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final participants = <lk.Participant>[
      if (_room.localParticipant != null) _room.localParticipant!,
      ..._room.remoteParticipants.values,
    ];

    return Scaffold(
      backgroundColor: Colors.grey[900],
      appBar: AppBar(
          title: Text(widget.roomName),
          backgroundColor: Colors.black,
          foregroundColor: Colors.white),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(16),
            color: Colors.black26,
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(Icons.graphic_eq,
                        color: _isConnected ? Colors.green : Colors.orange),
                    const SizedBox(width: 10),
                    Flexible(
                      child: Text(
                        _error ?? (_isConnected ? 'Connected to Audio Room' : 'Connecting...'),
                        style: const TextStyle(color: Colors.white, fontSize: 16),
                      ),
                    ),
                  ],
                ),
                if (_isConnected && !_room.canPlaybackAudio)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: ElevatedButton.icon(
                      onPressed: () async {
                        await _room.startAudio();
                        if (mounted) setState(() {});
                      },
                      icon: const Icon(Icons.volume_up),
                      label: const Text('Tap to enable sound'),
                    ),
                  ),
              ],
            ),
          ),
          Expanded(
            child: ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: participants.length,
              itemBuilder: (context, index) {
                final p = participants[index];
                final isTeacher = p.identity.startsWith('Teacher');
                final muted = p.isMuted;
                return Card(
                  color: Colors.grey[800],
                  margin: const EdgeInsets.only(bottom: 10),
                  child: ListTile(
                    leading: CircleAvatar(
                      backgroundColor: isTeacher ? Colors.blue : Colors.green,
                      child: Icon(isTeacher ? Icons.person : Icons.school, color: Colors.white),
                    ),
                    title: Text(p.identity,
                        style: const TextStyle(
                            color: Colors.white, fontWeight: FontWeight.bold)),
                    trailing: Icon(muted ? Icons.mic_off : Icons.mic,
                        color: muted ? Colors.red : Colors.green),
                  ),
                );
              },
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(24.0),
            child: Column(
              children: [
                ElevatedButton(
                  onPressed: _isConnected ? _toggleMic : null,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: _isMuted ? Colors.red : Colors.green,
                    padding: const EdgeInsets.all(20),
                    shape: const CircleBorder(),
                  ),
                  child: Icon(_isMuted ? Icons.mic_off : Icons.mic,
                      color: Colors.white, size: 40),
                ),
                const SizedBox(height: 10),
                Text(_isMuted ? 'Muted' : 'Unmuted',
                    style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}