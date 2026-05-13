#!/usr/bin/env python
# -*- coding: utf-8 -*-

def  _main():
	file_input = input("Write name of file:")
	if not (file_input[len(file_input)-4:] == ".txt"):
		print("File must be in .txt format.")
		exit()

	file_name = file_input[:-4]
	output_line = ""
	try:
		with open(file_input) as f:
			with open(file_name+"_preprocessed.txt", "a+") as o:
				for line in f:				
					line_split = line.split()

					#Throws away empty lines
					if line_split==[]:
						continue

					#Throws away first line beggining with From
					if "From" in line_split:
						continue
										
					for i in range(int(line_split[0]), int(line_split[1])+1):	        			
						for j in range(2, len(line_split)):
							output_line += " "+ line_split[j]
						o.write(str(i) + output_line + "\n")
						output_line = ""
	except:
		print("Wrong input file!")
		exit()

	passed=False  

	while(passed==False):
		time = input("Choose time - number or \"all\":")
		if (PositiveInt(time) or time=="all"):
			passed=True			
		else:
			print("Wrong time input!")
      
	passed=False  
	while(passed==False):
		column = input("Choose condition - number of column from left side or \"all\":")
		if (ColumnCheck(column) or column=="all"):
			passed=True
		else:
			print("Wrong condition input!")

	# So user is able to set condition from fist position
	if not column=="all":
		column = str(int(column)+2)
  
	with open(file_name+"_preprocessed.txt") as f:
		for line in f:
			if time=="all":
				allTime(line, column, file_name)
			else:
				singleTime(line, time, column, file_name)
    
  
def allTime(line, column, file_name):
	line_split = line.split()

	# Throws away lines with zero time
	if line_split[1]=="0":
		return

	if column=="all":
		columnAll(line_split, file_name)
	else:
		columnSingle(column, line_split, file_name)
 
def singleTime(line, time, column, file_name):
	line_split = line.split()
	if line_split[1]!=time:
		return

	if column=="all":
		columnAll(line_split, file_name)
	else:
		columnSingle(column, line_split, file_name)
        
def columnAll(line_split, file_name):
	for i in range(2, len(line_split)):
		with open(file_name+"_"+line_split[1]+"_"+str(i)+".txt", "a+") as o:
			o.write(line_split[0] + " " + line_split[i] + "\n")
        
def columnSingle(column, line_split, file_name):
	with open(file_name+"_"+line_split[1]+"_"+column+".txt", "a+") as o:
		o.write(line_split[0] + " " + line_split[int(column)] + "\n")


def ColumnCheck(s):
	try: 
		num = int(s)
		if (num>0):
			return True
		else:
			return False
	except ValueError:
		return False

def PositiveInt(s):
	try: 
		num = int(s)
		if (num>0):
			return True
		else:
			return False
	except ValueError:
		return False

if __name__ == '__main__':
	_main()
