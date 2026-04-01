# name = input("Enter your name: ")
# age = int(input("Enter your age: "))
# city = input("Enter your city: ")
#
# print(f"Hello {name}!")
# print(f"You are {age} years old and live in {city}.")
# print(f"Next year you will be {age + 1}.")
from itertools import count


# raw_data = "   Python AI Engineer   "
# print(f"{raw_data.strip().lower()}")

# age = "25"
# print(type(age))
# print(f"After 5 years : {int(age) + 5}")
# print(type(age))



# numbers = [1, 2, 3, 4, 5, 6, 7, 10, 13, 625]
# numbers.append(564)
# numbers.remove(7)
# print(numbers[6])


#
# dataset = [1, 2, 3, 4]
# avg = sum(dataset)/len(dataset)
# print(avg)

#
# nums = (1, 2, 2, 3)
# nums = list(set(nums))
# print(nums)

#
# person = {
#     "name": "Priyanshu",
#     "age": 28,
#     "city": "Ahmedabad"
# }
#
# for key, value in person.items():
#     print(f"key : {key}, value : {value}")


#
# data = [10, 20, 30]
# normalized = [int(x/10) for x in data]
# print(normalized)


#
# students = [
#     {"name": "A", "marks": 80},
#     {"name": "B", "marks": 60},
#     {"name": "C", "marks": 90}
# ]
#
# total = 0
# highest = students[0]["marks"]
# for student in students:
#     total += student["marks"]
#     if student["marks"] > highest:
#         highest = student["marks"]
#
# print(total/len(students))
# print(highest)



# product = {
#     "name": "Laptop",
#     "price": 50000
# }
#
# product["discount"] = 13
#
# final_price = product["price"]*(1-product["discount"]/100)
# print(final_price)

# nums = [1, 2, 3, 4, 5]
# doubled = [x*2 for x in nums]
# print(doubled)

#
# users = [
#     {
#         "name": "A",
#         "orders": [100, 200, 300]
#     },
#     {
#         "name": "B",
#         "orders": [50, 60]
#     }
# ]
#
# for user in users:
#     total = sum(user["orders"])
#     print(user["name"], total)


# matrix = [
#     [1, 2],
#     [3, 4]
# ]
#
# for row in matrix:
#     for val in row:
#         print(val)

#
# nums = [1, 2, 3, 4, 5, 6]
# even = [x for x in nums if x%2==0]
# odd = [x for x in nums if x%2!=0]
# print(even)
# print(odd)


# students = [
#     {"name": "A", "marks": 80},
#     {"name": "B", "marks": 40},
#     {"name": "C", "marks": 90}
# ]
#
# for student in students:
#     if student["marks"] > 50:
#         print("Pass")
#     else:
#         print("Fail")


#
# orders = [
#     {"user": "A", "amount": 250},
#     {"user": "B", "amount": 120},
#     {"user": "C", "amount": 500}
# ]
#
#
# revenue = 0
# for order in orders:
#     if order["amount"] > 200:
#         print(order)
#
#     revenue += order["amount"]
#
# print(revenue)



# users = [
#     {"name": "A", "orders": [100, 200]},
#     {"name": "B", "orders": [50]},
# ]
#
# for user in users:
#     print(f"{user["name"]} total = {sum(user["orders"])}")



# x = [1, 2, 3]
#
# for i in x:
#     if i == 2:
#         x.append(4)
#
# print(x)


#
# def greet(name="User"):
#     print(f"Hello {name}")
#
# greet()



# nums = [10, 20, 30]
#
# def average(data):
#     avg = sum(data) / len(data)
#     return avg
#
# av = average(nums)
# print(av)




#
# try:
#     x = int("abc")
#     y = 10 / 0
# except ValueError:
#     print("Value error occurred")
# except ZeroDivisionError:
#     print("Division error occurred")


#
# class Person:
#
#     def greet(self):
#         print("Hello")
#
# class Student(Person):
#     pass
#
# s = Student()
# s.greet()


#
# class DataProcessor:
#
#     def __init__(self, file_path):
#         self.file_path = file_path
#         self.data = []
#
#     def read_file(self):
#         import csv
#         with open(self.file_path, "r") as kdjfkjw:
#             self.data = list(csv.DictReader(kdjfkjw))
#
#     def clean_data(self):
#         clean = []
#         for row in self.data:
#             try:
#                 marks = int(row["marks"])
#                 clean.append({
#                     "name": row["name"],
#                     "marks": marks
#                 })
#             except:
#                 continue
#         self.data = clean
#
#     def ananlyze(self):
#         total = sum([x["marks"] for x in self.data])
#         avg = total/len(self.data)
#         return avg
#
#     def grade(self):
#         for row in self.data:
#             if row["marks"] >= 80:
#                 print(f"{row['name']}: grade A")
#             elif row["marks"] > 50 and row["marks"] < 80:
#                 print(f"{row['name']}: grade B")
#             else: print(f"{row['name']}: fail")
#
#
# # dp = DataProcessor("score.csv")
# # dp.read_file()
# # dp.clean_data()
# # dp.ananlyze()
# # dp.grade()
#
#
# class AdvancedProcessor(DataProcessor):
#
#     def students_passed(self):
#         pass_count = 0
#         fail_count = 0
#         for row in self.data:
#             if row["marks"] > 50:
#                 pass_count += 1
#             else:
#                 fail_count += 1
#         print(f" Pass count : {pass_count}")
#         print(f"Fail count : {fail_count}")
#
# ap = AdvancedProcessor("score.csv")
# # ap = DataProcessor("score.csv")
# ap.read_file()
# ap.clean_data()
# ap.ananlyze()
# ap.grade()
# # ap.students_passed()
#
# class A:
#     def show(self):
#         print("A")
#
# class B(A):
#     def show(self):
#         super().show()
#         print("B")
#
# obj = B()
# obj.show()



def parent(num):
    def first_child():
        return "I am the first child"
    return first_child # Returning the function object itself

my_func = parent(2)
print(my_func()) # Output: I am the first child