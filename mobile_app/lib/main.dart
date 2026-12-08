import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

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

/// Bluegum logo: an open book with a gum leaf growing from the spine.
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
    canvas.drawRRect(
      RRect.fromRectAndRadius(full, const Radius.circular(112)),
      bgPaint,
    );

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

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final TextEditingController _identifierController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _identifierController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    setState(() {
      _isLoading = true;
    });

    final String identifier = _identifierController.text.trim();
    final String password = _passwordController.text.trim();

    bool isEmail = identifier.contains('@');
    String endpoint = isEmail ? '/login' : '/login/student';

    // Changed 127.0.0.1 to localhost for web browser compatibility
    final url = Uri.parse('http://localhost:8000$endpoint');

    try {
      final Map<String, String> bodyData = isEmail
          ? {
              "email": identifier,
              "password": password,
            }
          : {
              "student_number": identifier,
              "password": password,
            };

      final response = await http.post(
        url,
        headers: {"Content-Type": "application/json"},
        body: jsonEncode(bodyData),
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        final String token = data['access_token'];
        final String role = data['role'];

        if (mounted) {
          if (role == 'teacher') {
            Navigator.pushReplacement(
              context,
              MaterialPageRoute(builder: (context) => TeacherDashboard(token: token)),
            );
          } else {
            Navigator.pushReplacement(
              context,
              MaterialPageRoute(builder: (context) => StudentDashboard(token: token)),
            );
          }
        }
      } else {
        final errorData = jsonDecode(response.body);
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Error: ${errorData['detail']}')),
          );
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Connection error. Is the backend running?')),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Center(child: BluegumLogo(size: 100)),
              const SizedBox(height: 20),
              const Text(
                'BLUEGUM ONLINE PLATFORM',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold, letterSpacing: 1.5),
              ),
              const SizedBox(height: 40),

              TextField(
                controller: _identifierController,
                decoration: const InputDecoration(
                  labelText: 'Email or Student Number',
                  border: OutlineInputBorder(),
                  prefixIcon: Icon(Icons.person),
                ),
              ),
              const SizedBox(height: 16),

              TextField(
                controller: _passwordController,
                obscureText: true,
                decoration: const InputDecoration(
                  labelText: 'Password',
                  border: OutlineInputBorder(),
                  prefixIcon: Icon(Icons.lock),
                ),
              ),
              const SizedBox(height: 24),

              ElevatedButton(
                onPressed: _isLoading ? null : _login,
                style: ElevatedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 16),
                  backgroundColor: Colors.blue,
                  foregroundColor: Colors.white,
                ),
                child: _isLoading
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text('LOGIN', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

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
            onPressed: () {
              Navigator.pushReplacement(
                context,
                MaterialPageRoute(builder: (context) => const LoginScreen()),
              );
            },
          )
        ],
      ),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.dashboard, size: 80, color: Colors.blue),
            const SizedBox(height: 20),
            const Text(
              'Welcome, Teacher!',
              style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 40),
            ElevatedButton.icon(
              onPressed: () {
                Navigator.push(
                  context,
                  MaterialPageRoute(builder: (context) => CreateClassScreen(token: token)),
                );
              },
              icon: const Icon(Icons.add),
              label: const Text('Create New Class'),
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 30, vertical: 15),
              ),
            ),
            const SizedBox(height: 20),
            ElevatedButton.icon(
              onPressed: () {
                Navigator.push(
                  context,
                  MaterialPageRoute(builder: (context) => MyClassesScreen(token: token)),
                );
              },
              icon: const Icon(Icons.list),
              label: const Text('View My Classes'),
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 30, vertical: 15),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class CreateClassScreen extends StatefulWidget {
  final String token;
  const CreateClassScreen({super.key, required this.token});

  @override
  State<CreateClassScreen> createState() => _CreateClassScreenState();
}

class _CreateClassScreenState extends State<CreateClassScreen> {
  final TextEditingController _nameController = TextEditingController();
  final TextEditingController _subjectController = TextEditingController();
  final TextEditingController _gradeController = TextEditingController();
  bool _isLoading = false;

  Future<void> _createClass() async {
    setState(() => _isLoading = true);

    // Changed 127.0.0.1 to localhost
    final url = Uri.parse('http://localhost:8000/classes/create');
    
    try {
      final response = await http.post(
        url,
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}",
        },
        body: jsonEncode({
          "name": _nameController.text.trim(),
          "subject": _subjectController.text.trim(),
          "grade": _gradeController.text.trim(),
        }),
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Class Created! Code: ${data['class_code']}')),
          );
          Navigator.pop(context); 
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Failed to create class.')),
          );
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Connection error.')),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Create New Class'), backgroundColor: Colors.blue, foregroundColor: Colors.white),
      body: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _nameController,
              decoration: const InputDecoration(labelText: 'Class Name (e.g., RE Grade 11)', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _subjectController,
              decoration: const InputDecoration(labelText: 'Subject (e.g., Religious Education)', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _gradeController,
              decoration: const InputDecoration(labelText: 'Grade (e.g., 11)', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: _isLoading ? null : _createClass,
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 16),
                backgroundColor: Colors.blue,
                foregroundColor: Colors.white,
              ),
              child: _isLoading 
                  ? const CircularProgressIndicator(color: Colors.white)
                  : const Text('CREATE CLASS', style: TextStyle(fontWeight: FontWeight.bold)),
            ),
          ],
        ),
      ),
    );
  }
}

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
    // Changed 127.0.0.1 to localhost
    final url = Uri.parse('http://localhost:8000/teacher/my-classes');
    try {
      final response = await http.get(
        url,
        headers: {"Authorization": "Bearer ${widget.token}"},
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        setState(() {
          _classes = data['classes'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('My Classes'), backgroundColor: Colors.blue, foregroundColor: Colors.white),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _classes.isEmpty
              ? const Center(child: Text('No classes found. Create one!'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _classes.length,
                  itemBuilder: (context, index) {
                    final cls = _classes[index];
                    return Card(
                      margin: const EdgeInsets.only(bottom: 12),
                      child: ListTile(
                        leading: const Icon(Icons.class_, color: Colors.blue, size: 40),
                        title: Text(cls['name'], style: const TextStyle(fontWeight: FontWeight.bold)),
                        subtitle: Text('Subject: ${cls['subject']} | Grade: ${cls['grade']}\nCode: ${cls['class_code']}'),
                        isThreeLine: true,
                        trailing: const Icon(Icons.arrow_forward_ios, size: 16),
                        onTap: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (context) => TeacherClassDetailsScreen(
                                token: widget.token,
                                classId: cls['id'],
                                className: cls['name'],
                                classCode: cls['class_code'],
                              ),
                            ),
                          );
                        },
                      ),
                    );
                  },
                ),
    );
  }
}

class TeacherClassDetailsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;
  final String classCode;

  const TeacherClassDetailsScreen({
    super.key, 
    required this.token, 
    required this.classId, 
    required this.className,
    required this.classCode,
  });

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
    // Changed 127.0.0.1 to localhost
    final url = Uri.parse('http://localhost:8000/classes/${widget.classId}/register');
    try {
      final response = await http.get(
        url,
        headers: {"Authorization": "Bearer ${widget.token}"},
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        setState(() {
          _students = data['students'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      setState(() => _isLoading = false);
    }
  }

  Future<void> _startLiveClass(BuildContext context) async {
    final TextEditingController topicController = TextEditingController();
    
    String? topicTitle = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Start Live Class'),
        content: TextField(
          controller: topicController,
          decoration: const InputDecoration(labelText: 'Enter Topic (e.g., Introduction)'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () => Navigator.pop(context, topicController.text.trim()),
            child: const Text('Start'),
          ),
        ],
      ),
    );

    if (topicTitle == null || topicTitle.isEmpty) return;

    // Changed 127.0.0.1 to localhost
    final topicUrl = Uri.parse('http://localhost:8000/classes/${widget.classId}/topics');
    try {
      final topicResponse = await http.post(
        topicUrl,
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}",
        },
        body: jsonEncode({"title": topicTitle, "notes_content": "Live session notes"}),
      );

      if (topicResponse.statusCode != 200) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Failed to create topic')));
        return;
      }
      
      final topicData = jsonDecode(topicResponse.body);
      final int topicId = topicData['id'];

      // Changed 127.0.0.1 to localhost
      final liveUrl = Uri.parse('http://localhost:8000/classes/${widget.classId}/start-live');
      final liveResponse = await http.post(
        liveUrl,
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}",
        },
        body: jsonEncode({"topic_id": topicId}),
      );

      if (liveResponse.statusCode == 200) {
        final liveData = jsonDecode(liveResponse.body);
        final String liveCode = liveData['live_code'];

        if (mounted) {
          showDialog(
            context: context,
            barrierDismissible: false,
            builder: (context) => AlertDialog(
              title: const Text('🔴 LIVE NOW'),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text('Share this Live Code with your students:'),
                  const SizedBox(height: 20),
                  Text(liveCode, style: const TextStyle(fontSize: 32, fontWeight: FontWeight.bold, color: Colors.red)),
                ],
              ),
              actions: [
                TextButton(
                  onPressed: () {
                    Navigator.pop(context);
                  }, 
                  child: const Text('END CLASS (Coming Soon)'),
                ),
              ],
            ),
          );
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Failed to start live class')));
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Connection error')));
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
      ),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(20),
            color: Colors.blue.shade50,
            child: Column(
              children: [
                const Text('Class Code', style: TextStyle(color: Colors.blue, fontWeight: FontWeight.bold)),
                const SizedBox(height: 5),
                Text(widget.classCode, style: const TextStyle(fontSize: 28, fontWeight: FontWeight.bold, letterSpacing: 2)),
              ],
            ),
          ),
          
          const Padding(
            padding: EdgeInsets.all(16.0),
            child: Text('Student Register', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          ),
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : _students.isEmpty
                    ? const Center(child: Text('No students enrolled yet.'))
                    : ListView.builder(
                        itemCount: _students.length,
                        itemBuilder: (context, index) {
                          final student = _students[index];
                          return ListTile(
                            leading: CircleAvatar(
                              backgroundColor: Colors.blue.shade100,
                              child: Text(student['full_name'][0].toUpperCase()),
                            ),
                            title: Text(student['full_name']),
                            subtitle: Text(student['student_number']),
                          );
                        },
                      ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _startLiveClass(context),
        backgroundColor: Colors.red,
        icon: const Icon(Icons.mic, color: Colors.white),
        label: const Text('START LIVE CLASS', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
      ),
    );
  }
}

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
    _fetchMyClasses();
  }

  Future<void> _fetchMyClasses() async {
    // Changed 127.0.0.1 to localhost
    final url = Uri.parse('http://localhost:8000/student/my-classes');
    try {
      final response = await http.get(
        url,
        headers: {"Authorization": "Bearer ${widget.token}"},
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        setState(() {
          _classes = data['classes'];
          _isLoading = false;
        });
      } else {
        setState(() => _isLoading = false);
      }
    } catch (e) {
      setState(() => _isLoading = false);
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
            onPressed: () {
              Navigator.pushReplacement(
                context,
                MaterialPageRoute(builder: (context) => const LoginScreen()),
              );
            },
          )
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : _classes.isEmpty
              ? const Center(child: Text('No classes found. Ask your teacher to add you.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _classes.length,
                  itemBuilder: (context, index) {
                    final cls = _classes[index];
                    return Card(
                      margin: const EdgeInsets.only(bottom: 12),
                      child: ListTile(
                        leading: const Icon(Icons.book, color: Colors.green, size: 40),
                        title: Text(cls['name'], style: const TextStyle(fontWeight: FontWeight.bold)),
                        subtitle: Text('Teacher: ${cls['teacher_name']}'),
                        trailing: const Icon(Icons.arrow_forward_ios, size: 16),
                        onTap: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (context) => StudentClassDetailsScreen(
                                token: widget.token,
                                classId: cls['id'],
                                className: cls['name'],
                              ),
                            ),
                          );
                        },
                      ),
                    );
                  },
                ),
    );
  }
}

class StudentClassDetailsScreen extends StatefulWidget {
  final String token;
  final int classId;
  final String className;

  const StudentClassDetailsScreen({
    super.key, 
    required this.token, 
    required this.classId, 
    required this.className,
  });

  @override
  State<StudentClassDetailsScreen> createState() => _StudentClassDetailsScreenState();
}

class _StudentClassDetailsScreenState extends State<StudentClassDetailsScreen> {
  final TextEditingController _codeController = TextEditingController();
  bool _isJoining = false;

  Future<void> _joinLiveClass() async {
    final code = _codeController.text.trim();
    if (code.isEmpty) return;

    setState(() => _isJoining = true);

    // Changed 127.0.0.1 to localhost
    final url = Uri.parse('http://localhost:8000/live/join-room');
    try {
      final response = await http.post(
        url,
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer ${widget.token}",
        },
        body: jsonEncode({"live_code": code}),
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (mounted) {
          showDialog(
            context: context,
            builder: (context) => AlertDialog(
              title: const Text('🎙️ Joined Live Class!'),
              content: Text('Welcome, ${data['identity']}!\n\n(In the next step, we will connect the real audio here).'),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(context),
                  child: const Text('OK'),
                )
              ],
            ),
          );
        }
      } else {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Invalid or expired Live Code.')),
          );
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Connection error.')),
        );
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
        foregroundColor: Colors.white,
      ),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24.0),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(Icons.live_tv, size: 80, color: Colors.green),
              const SizedBox(height: 20),
              const Text(
                'Join Live Class',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 10),
              const Text(
                'Enter the Live Code shared by your teacher.',
                textAlign: TextAlign.center,
                style: TextStyle(color: Colors.grey),
              ),
              const SizedBox(height: 40),
              TextField(
                controller: _codeController,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 24, letterSpacing: 4, fontWeight: FontWeight.bold),
                decoration: const InputDecoration(
                  hintText: 'LIVE-1234',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _isJoining ? null : _joinLiveClass,
                style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.green,
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(horizontal: 40, vertical: 16),
                ),
                child: _isJoining 
                    ? const CircularProgressIndicator(color: Colors.white)
                    : const Text('JOIN NOW', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}