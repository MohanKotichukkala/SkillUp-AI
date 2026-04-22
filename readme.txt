

-- Create database
CREATE DATABASE studybuddy;
USE studybuddy;

-- Students table
CREATE TABLE students (
    student_id INT AUTO_INCREMENT PRIMARY KEY,
    student_name VARCHAR(100) NOT NULL,
    student_email VARCHAR(100) UNIQUE NOT NULL,
    student_password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Subjects table
CREATE TABLE subjects (
    subject_id INT AUTO_INCREMENT PRIMARY KEY,
    subject_name VARCHAR(100) NOT NULL
);

-- Enrollments table
CREATE TABLE enrollments (
    enrollment_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    subject_id INT NOT NULL,
    duration_type ENUM('2_weeks','1_month','3_months') NOT NULL,
    enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id)
);

-- Master Plans (pre-defined plan for each subject)
CREATE TABLE master_plans (
    plan_id INT AUTO_INCREMENT PRIMARY KEY,
    subject_id INT NOT NULL,
    day_number INT NOT NULL,
    topic VARCHAR(255) NOT NULL,
    youtube_link VARCHAR(255),
    duration_type ENUM('2_weeks','1_month','3_months') NOT NULL,
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id)
);

-- Study Plans (copied from master_plans after enrollment)
CREATE TABLE study_plans (
    plan_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    subject_id INT NOT NULL,
    day_number INT NOT NULL,
    topic VARCHAR(255) NOT NULL,
    completed BOOLEAN DEFAULT FALSE,
    youtube_link VARCHAR(255),
    duration_type ENUM('2_weeks','1_month','3_months') NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id)
);

-- Analytics (track hours spent)
CREATE TABLE analytics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    study_date DATE,
    hours_spent INT,
    FOREIGN KEY (student_id) REFERENCES students(student_id)
);




INSERT INTO subjects (subject_name) VALUES 
('Python Programming'),
('Web Development'),
('Data Structures & Algorithms'),
('Machine Learning'),
('Java Programming'),
('Database & MySQL'),
('React.js'),
('Cloud Computing (AWS)');





-- 2 Weeks Plan (14 days)
INSERT INTO master_plans (subject_id, duration_type, day_number, topic, youtube_link) VALUES
(1,'2_weeks',1,'Introduction to Python','https://youtu.be/rfscVS0vtbw'),
(1,'2_weeks',2,'Variables and Data Types','https://youtu.be/kqtD5dpn9C8'),
(1,'2_weeks',3,'Input and Output','https://youtu.be/YfO28Ihehbk'),
(1,'2_weeks',4,'Operators','https://youtu.be/vLqTf2b6GZw'),
(1,'2_weeks',5,'Conditional Statements (if-else)','https://youtu.be/f4KOjWS_KZs'),
(1,'2_weeks',6,'Loops (for, while)','https://youtu.be/6iF8Xb7Z3wQ'),
(1,'2_weeks',7,'Break and Continue','https://youtu.be/FZz9cF4nK-s'),
(1,'2_weeks',8,'Lists','https://youtu.be/Eaz5e6M8tL4'),
(1,'2_weeks',9,'Tuples and Sets','https://youtu.be/5R1EOgZ0X7E'),
(1,'2_weeks',10,'Dictionaries','https://youtu.be/daefaLgNkw0'),
(1,'2_weeks',11,'Functions','https://youtu.be/NSbOtYzIQI0'),
(1,'2_weeks',12,'Lambda Functions','https://youtu.be/25ovCm9jKfA'),
(1,'2_weeks',13,'Modules and Packages','https://youtu.be/CqvZ3vGoGs0'),
(1,'2_weeks',14,'Mini Project & Revision','https://youtu.be/8ext9G7xspg');

-- 1 Month Plan (30 days, lighter pace, deeper topics)
INSERT INTO master_plans (subject_id, duration_type, day_number, topic, youtube_link) VALUES
(1,'1_month',1,'Introduction to Python','https://youtu.be/rfscVS0vtbw'),
(1,'1_month',2,'Variables and Data Types','https://youtu.be/kqtD5dpn9C8'),
(1,'1_month',3,'Input and Output','https://youtu.be/YfO28Ihehbk'),
(1,'1_month',4,'Operators','https://youtu.be/vLqTf2b6GZw'),
(1,'1_month',5,'Conditional Statements (if-else)','https://youtu.be/f4KOjWS_KZs'),
(1,'1_month',6,'Loops (for, while)','https://youtu.be/6iF8Xb7Z3wQ'),
(1,'1_month',7,'Break and Continue','https://youtu.be/FZz9cF4nK-s'),
(1,'1_month',8,'Lists','https://youtu.be/Eaz5e6M8tL4'),
(1,'1_month',9,'Tuples','https://youtu.be/5R1EOgZ0X7E'),
(1,'1_month',10,'Sets','https://youtu.be/5R1EOgZ0X7E'),
(1,'1_month',11,'Dictionaries','https://youtu.be/daefaLgNkw0'),
(1,'1_month',12,'Functions','https://youtu.be/NSbOtYzIQI0'),
(1,'1_month',13,'Lambda Functions','https://youtu.be/25ovCm9jKfA'),
(1,'1_month',14,'Modules and Packages','https://youtu.be/CqvZ3vGoGs0'),
(1,'1_month',15,'File Handling','https://youtu.be/Uh2ebFW8OYM'),
(1,'1_month',16,'Exceptions','https://youtu.be/NIWwJbo-9_8'),
(1,'1_month',17,'Object-Oriented Programming','https://youtu.be/JeznW_7DlB0'),
(1,'1_month',18,'Classes & Objects','https://youtu.be/JeznW_7DlB0'),
(1,'1_month',19,'Inheritance & Polymorphism','https://youtu.be/rw6RCww-D2g'),
(1,'1_month',20,'Modules & Packages','https://youtu.be/CqvZ3vGoGs0'),
(1,'1_month',21,'Decorators','https://youtu.be/FsAPt_9Bf3U'),
(1,'1_month',22,'Generators','https://youtu.be/bD05uGo_sVI'),
(1,'1_month',23,'Regular Expressions','https://youtu.be/K8L6KVGG-7o'),
(1,'1_month',24,'Virtual Environments','https://youtu.be/N5vscPTWKOk'),
(1,'1_month',25,'pip & Libraries','https://youtu.be/hEGP2zXBll0'),
(1,'1_month',26,'Working with CSV/JSON','https://youtu.be/9N6a-VLBa2I'),
(1,'1_month',27,'Python Standard Library Overview','https://youtu.be/0oTh1CXRaQ0'),
(1,'1_month',28,'Mini Project & Revision','https://youtu.be/8ext9G7xspg'),
(1,'1_month',29,'Revision','https://youtu.be/8ext9G7xspg'),
(1,'1_month',30,'Practice Exercises','https://youtu.be/8ext9G7xspg');

-- 3 Months Plan (90 days, slow pace, detailed)
INSERT INTO master_plans (subject_id, duration_type, day_number, topic, youtube_link) VALUES
(1,'3_months',1,'Introduction to Python','https://youtu.be/rfscVS0vtbw'),
(1,'3_months',2,'Variables and Data Types','https://youtu.be/kqtD5dpn9C8'),
(1,'3_months',3,'Input and Output','https://youtu.be/YfO28Ihehbk'),
(1,'3_months',4,'Operators','https://youtu.be/vLqTf2b6GZw'),
(1,'3_months',5,'Conditional Statements (if-else)','https://youtu.be/f4KOjWS_KZs'),
(1,'3_months',6,'Loops (for, while)','https://youtu.be/6iF8Xb7Z3wQ'),
(1,'3_months',7,'Break and Continue','https://youtu.be/FZz9cF4nK-s'),
(1,'3_months',8,'Lists & Tuples','https://youtu.be/Eaz5e6M8tL4'),
(1,'3_months',9,'Sets & Dictionaries','https://youtu.be/5R1EOgZ0X7E'),
(1,'3_months',10,'Functions & Lambda','https://youtu.be/NSbOtYzIQI0'),
(1,'3_months',11,'Modules & Packages','https://youtu.be/CqvZ3vGoGs0'),
(1,'3_months',12,'File Handling','https://youtu.be/Uh2ebFW8OYM'),
(1,'3_months',13,'Exceptions','https://youtu.be/NIWwJbo-9_8'),
(1,'3_months',14,'OOP Basics','https://youtu.be/JeznW_7DlB0'),
(1,'3_months',15,'Classes & Objects','https://youtu.be/JeznW_7DlB0'),
(1,'3_months',16,'Inheritance','https://youtu.be/rw6RCww-D2g'),
(1,'3_months',17,'Polymorphism','https://youtu.be/rw6RCww-D2g'),
(1,'3_months',18,'Decorators','https://youtu.be/FsAPt_9Bf3U'),
(1,'3_months',19,'Generators','https://youtu.be/bD05uGo_sVI'),
(1,'3_months',20,'Regular Expressions','https://youtu.be/K8L6KVGG-7o'),
(1,'3_months',21,'Virtual Environments','https://youtu.be/N5vscPTWKOk'),
(1,'3_months',22,'pip & Libraries','https://youtu.be/hEGP2zXBll0'),
(1,'3_months',23,'Working with CSV/JSON','https://youtu.be/9N6a-VLBa2I'),
(1,'3_months',24,'Python Standard Library Overview','https://youtu.be/0oTh1CXRaQ0'),
(1,'3_months',25,'Project Planning','https://youtu.be/8ext9G7xspg'),
(1,'3_months',26,'Mini Project Part 1','https://youtu.be/8ext9G7xspg'),
(1,'3_months',27,'Mini Project Part 2','https://youtu.be/8ext9G7xspg'),
(1,'3_months',28,'Revision','https://youtu.be/8ext9G7xspg'),
(1,'3_months',29,'Practice Exercises','https://youtu.be/8ext9G7xspg'),
(1,'3_months',30,'Final Project & Review','https://youtu.be/8ext9G7xspg');

--here you need to add more subjects manually okay so you can see the status

ALTER TABLE enrollments MODIFY COLUMN duration_type VARCHAR(20);
ALTER TABLE study_plans MODIFY COLUMN duration_type VARCHAR(20);