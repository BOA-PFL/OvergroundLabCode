# -*- coding: utf-8 -*-
"""
Created on Thu Jul  9 13:55:28 2020

@author: Daniel.Feeney
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
import scipy.signal as sig
import tkinter as tk
from tkinter import messagebox
from OvergroundFunctions import (findLandings, findTakeoffs, movAvgForce,
                                 movSDForce, findBW, findStabilization,
                                 askDataCheck, loadProcessingDecisions, saveProcessingDecision)


# Define constants and options
fThresh = 40 #below this value will be set to 0.
save_on = 0 #will write to spreadsheet if 1 entered
# 0 = no data check, nothing is asked or recorded
# 1 = ask only about trials with no recorded decision (the normal setting)
# 2 = re-review EVERY trial, including ones previously rejected. Use after
#     changing processing, when earlier decisions may no longer hold. This
#     mode is good for reruning files with a different threshold or examining
#     files after a different filter has been applied.
data_check = 1

# Read in balance file
fPath = 'Z:\\Testing Segments\\Outdoor\\Hike_Trek\\2025\\2025_Mechanistic_LiteHikeInternalPanels_Adidas\\Overground\\'
fileExt = r".txt"
#entries = [fName for fName in os.listdir(fPath) if fName.endswith(fileExt) and fName.count('SLL')]
entries = [fName for fName in os.listdir(fPath) if fName.endswith(fileExt) and not fName.startswith('0_')]

# Names this script's decision file, 0_ProcessingDecisions_<scriptName>.csv.
# One data folder is often read by several scripts, and a trial that is no
# good for one analysis can be fine for another, so each keeps its own
# record rather than one script's rejection governing the rest.
scriptName = 'OvergroundHike'

# Data-quality decisions recorded by previous runs of this script. Loading
# these is what stops a trial being judged twice. Rejected files are left
# where they are so they can still be opened and looked at - it is this
# record, not the folder, that decides what gets processed.
decisions = loadProcessingDecisions(fPath, scriptName)

# Results from an out-of-date copy of this script will not match anyone
# else's. Asked only when nothing has been decided here yet: a decision file
# means the question was answered on an earlier run of this dataset.
if len(decisions) == 0:
    # Give this dialog its own window and put it in front. It is the first
    # thing the script does, so unlike the data check further down there is no
    # figure on screen to pull focus, and a borrowed default root can open the
    # box behind Spyder - which just looks like the script has hung.
    dialogRoot = tk.Tk()
    dialogRoot.withdraw()
    dialogRoot.attributes('-topmost', True)
    upToDate = messagebox.askyesno("Question", "Is this script up to date with main?",
                                   parent = dialogRoot)
    dialogRoot.destroy()
    # A plain error rather than SystemExit: these scripts get run a cell at a
    # time, and SystemExit can take the console with it. This stops just as
    # firmly, prints the reason, and leaves the console alone.
    if upToDate == False:
        raise RuntimeError('Pull this script from main before processing')


### set plot font size ###
SMALL_SIZE = 14
MEDIUM_SIZE = 16
BIGGER_SIZE = 18

plt.rc('font', size=SMALL_SIZE)          # controls default text sizes
plt.rc('axes', titlesize=SMALL_SIZE)     # fontsize of the axes title
plt.rc('axes', labelsize=MEDIUM_SIZE)    # fontsize of the x and y labels
plt.rc('xtick', labelsize=SMALL_SIZE)    # fontsize of the tick labels
plt.rc('ytick', labelsize=SMALL_SIZE)    # fontsize of the tick labels
plt.rc('legend', fontsize=SMALL_SIZE)    # legend fontsize
plt.rc('figure', titlesize=BIGGER_SIZE)  # fontsize of the figure title

## Preallocation
stabilization = []
sdFz = []
ct = []
subName = []
movements = []
tmpConfig = []
order = []
plate = []
badFileList = []

RankleEvMom = []
RankleInMom = []

RkneeABDMom = []
RkneeADDMom = []
RkneeAbAdROM = []

LankleEvMom = []
LankleInMom = []

LkneeABDMom = []
LkneeADDMom = []
LkneeAbAdROM = []



for fName in entries:
    # try:
        """
        loop through the selected files and obtain values for stabilization time
        Start by looping through files and getting meta data
        Then loop through landings on the force plate for stabilization time
        """
        # Clear the previous trial's cyclic detections. They are assigned
        # inside conditionals, so a trial that skips a detection would keep
        # the last trial's events and be processed against them silently.
        landings = []
        takeoffs = []
        landings2 = []
        takeoffs2 = []

        dat = pd.read_csv(fPath+fName,sep='\t', skiprows = 8, header = 0)
        print('Processing:',fName)

        # The collection frequency comes from the file header rather than
        # being assumed. Line 4 of the export reads "200.000 // Sampling
        # rate"; skiprows=[2] drops the source-file line, which carries four
        # fields rather than two, and the blank line is skipped by pandas.
        descr = pd.read_csv(fPath + fName, sep = '\t', nrows = 5, header = None,
                            skiprows = [2])
        frequency = float(descr.iloc[2, 0])

        
        ##Parse file name into subject and configuration 
        config = fName.split(sep = "_")[1]
        tmpMove = fName.split(sep = "_")[2] 
        forder = fName.split(sep = "_")[3][0]
        tmpName = fName.split(sep = "_")[0]
        
        # Filter force
        # forceZ = np.array(dat.FP4_GRF_Z)
        forceZ = np.array(dat.FP2_GRF_Z)
        #fThresh = max(forceZ) *.2
        forceZ[forceZ<fThresh] = 0 
        forceZ4 = np.array(dat.FP4_GRF_Z)
        forceZ4[forceZ4<fThresh] = 0
        
        ## find the landings and takeoffs of the FP as vectors
        # Hiking landings are discrete and well separated, so the
        # detection can be strict: the force has to still be above 300 N
        # ten samples on, no two landings inside 300 samples, and a
        # takeoff has to still read zero 5 and 10 samples later.
        landings = findLandings(forceZ, fThresh, confirmForce = 300, minGap = 300)
        takeoffs = findTakeoffs(forceZ, fThresh, holdOffsets = (5, 10))
        landings2 = findLandings(forceZ4, fThresh, confirmForce = 300, minGap = 300)
        takeoffs2 = findTakeoffs(forceZ4, fThresh, holdOffsets = (5, 10))
        
        
        if len(landings) > len(takeoffs):
            takeoffs.append((landings[len(landings)-1] + 500))
        # landings.extend(findLandings(forceZ4, fThresh))
        # takeoffs.extend(findTakeoffs(forceZ4, fThresh))
        # landings.sort() 
        # takeoffs.sort()
        
        for to in range((len(takeoffs2)-1)):
            if takeoffs2[to+1]-takeoffs2[to] < 500:
                takeoffs2.pop(to) # remove this takeoff
        
        # if (tmpName == 'SarahMegiligan') and(config == 'IM') and (forder == '6'):
        #     takeoffs.pop(1)
            
        # side to side task
        # plt.figure()
        # plt.plot(forceZ4)
        # plt.plot(forceZ)
        # plt.figure()
        # plt.plot(dat.LAnkleMoment_Frontal)
        # plt.plot(dat.LAnkleAngle_Frontal)
        # plt.plot(dat.LKneeMoment_Frontal)
        # plt.plot(dat.LKneeAngle_Frontal)
        
        # A trial rejected in a previous run is skipped. The file is still
        # there to open and look at: the recorded decision governs, not the
        # folder
        priorDecision = decisions.get(fName, '')
        if priorDecision == 'bad' and data_check != 2:
            print('Previously excluded, skipping: ' + fName)
            continue

        ## For each landing, calculate rolling averages and time to stabilize
        answer = True # if data check is off.
        if priorDecision == 'good' and data_check == 1:
            print('Previously accepted, not asking again: ' + fName)
        elif data_check >= 1:
            # Four rows, one per metric, and two columns, one per side. A 6x2
            # grid was used for eight panels, so they were crammed into the top
            # two thirds of the figure with the bottom third empty. Every panel
            # also carried its own title and y label, most of them repeats,
            # which is what was running into the data.
            #
            # constrained_layout makes room for the labels rather than leaving
            # matplotlib to overlap them. The figure is deliberately wide: at
            # the default size eight panels have no space to be read in.
            fig, axes = plt.subplots(4, 2, figsize = (13, 9), sharex = 'col',
                                     constrained_layout = True)
            fig.suptitle(fName)

            # takeoffs can hold an index past the end of the signal: where a
            # landing had no matching takeoff one is invented 500 samples on.
            leftTO = [idx for idx in takeoffs if idx < len(forceZ)]
            rightTO = [idx for idx in takeoffs2 if idx < len(forceZ4)]

            # Each contact as a (landing, takeoff) pair, so every panel can
            # show when the foot was on the plate. Paired by taking the first
            # takeoff after each landing rather than zipping the two lists:
            # they are detected independently, so one missed takeoff would
            # otherwise shade from one contact straight across into the next.
            leftSpans = []
            for start in landings:
                after = [idx for idx in leftTO if idx > start]
                if len(after) > 0:
                    leftSpans.append((start, after[0]))

            rightSpans = []
            for start in landings2:
                after = [idx for idx in rightTO if idx > start]
                if len(after) > 0:
                    rightSpans.append((start, after[0]))

            # Metric down the left edge, side across the top, so no panel
            # needs a label of its own. None for the y limits means autoscale.
            rows = [('Force (N)', forceZ, forceZ4, None),
                    ('Ankle In/Ev (Nm)', dat.LAnkleMoment_Frontal,
                     dat.RAnkleMoment_Frontal, (-50, 100)),
                    ('Knee Flex/Ex (Nm)', dat.LKneeMoment_Sagittal,
                     dat.RKneeMoment_Sagittal, (-50, 200)),
                    ('Knee AB/AD (Nm)', dat.LKneeMoment_Frontal,
                     dat.RKneeMoment_Frontal, (-50, 100))]

            for rowNo in range(len(rows)):
                yLabel, leftSig, rightSig, yLimits = rows[rowNo]

                # Shade the contacts first so the traces draw over them
                for spanStart, spanEnd in leftSpans:
                    axes[rowNo, 0].axvspan(spanStart, spanEnd, color = 'tab:orange',
                                           alpha = 0.15)
                for spanStart, spanEnd in rightSpans:
                    axes[rowNo, 1].axvspan(spanStart, spanEnd, color = 'tab:orange',
                                           alpha = 0.15)

                axes[rowNo, 0].plot(leftSig)
                axes[rowNo, 1].plot(rightSig)
                axes[rowNo, 0].set_ylabel(yLabel)

                if yLimits is not None:
                    axes[rowNo, 0].set_ylim(yLimits)
                    axes[rowNo, 1].set_ylim(yLimits)

            # The detections, on the force panels. The question below asks
            # whether the data is clean, and that turns on whether these landed
            # where they should - they were not drawn at all before.
            axes[0, 0].plot(landings, forceZ[landings], 'go', label = 'Landing')
            axes[0, 0].plot(leftTO, forceZ[leftTO], 'rx', label = 'Takeoff')
            axes[0, 1].plot(landings2, forceZ4[landings2], 'go', label = 'Landing')
            axes[0, 1].plot(rightTO, forceZ4[rightTO], 'rx', label = 'Takeoff')
            axes[0, 0].axvspan(np.nan, np.nan, color = 'tab:orange', alpha = 0.15,
                               label = 'On the plate')
            axes[0, 0].legend(fontsize = 8, loc = 'upper right')

            axes[0, 0].set_title('Left  (FP2)')
            axes[0, 1].set_title('Right  (FP4)')
            axes[3, 0].set_xlabel('Sample')
            axes[3, 1].set_xlabel('Sample')

            # plt.autoscale() used to sit here. It acts on the current axes
            # only, which was the last panel, so it silently threw away the
            # y limits that had just been set on it.
            plt.show(block = False)
            plt.pause(0.1)

            answer = askDataCheck()
            plt.close('all')

        # Record the decision straight away, inside the loop, so a run that
        # fails later keeps every decision made so far
        if answer is not None and (priorDecision == '' or data_check == 2):
            if answer == False:
                saveProcessingDecision(fPath, scriptName, fName, 'bad',
                                       Subject=tmpName, Config=config,
                                       reason='rejected at the data check')
            else:
                saveProcessingDecision(fPath, scriptName, fName, 'good',
                                       Subject=tmpName, Config=config)

        if answer == False:
            print('Adding file to bad file list')
            badFileList.append(fName)
        
        if answer == True:
            plt.close('all')
            print('Estimating point estimates')
        
            for ind, landing in enumerate(landings):                    
                    movements.append(tmpMove)
                    subName.append(tmpName)
                    tmpConfig.append(config)
                    order.append(forder)
                    plate.append('2')
                    
                    if tmpMove == 'LHS':
                        sdFz.append(np.std(forceZ[landing + 100 : landing + 400]))
                        avgF = movAvgForce(forceZ, landing, landing + 200, 10)
                        sdF = movSDForce(forceZ, landing, landing + 200, 10)
                        subBW = findBW(avgF)
                        
                        try:
                            stabilization.append(findStabilization(avgF, sdF, subBW)/frequency)
                        except:
                            stabilization.append('NaN')
                            
                    if tmpMove == 'SDS':
                        stabilization.append('NaN')
                        sdFz.append('NaN')
                    #tmpStab = findStabilization(avgF, sdF)
                    
                    ###   ---- Contact Time ---- ##
                    ct.append((takeoffs[ind] - landings[ind])/frequency)
                    
                    
                    ###   ---- Pk Moments ---- ##
                    if np.isnan(sum(dat.RKneeMoment_Frontal[landing : landing + 200])):
                        RankleInMom.append(np.nan)
                        RankleEvMom.append(np.nan)
                    else:
                        RankleInMom.append(max(dat.RAnkleMoment_Frontal[landing : landing + 200]))
                        RankleEvMom.append(min(dat.RAnkleMoment_Frontal[landing : landing + 200]))
                   
                    if np.isnan(sum(dat.RKneeMoment_Frontal[landing : landing + 200])):
                        RkneeABDMom.append(np.nan)
                        RkneeADDMom.append(np.nan)
                    else:
                        RkneeABDMom.append(min(dat.RKneeMoment_Frontal[landing : landing + 200]))
                        RkneeADDMom.append(max(dat.RKneeMoment_Frontal[landing : landing + 200]))
                        
                    if np.isnan(sum(dat.RKneeAngle_Frontal[landing : landing + 200])):
                        RkneeAbAdROM.append(np.nan)
                    else:
                        RkneeAbAdROM.append(max(dat.RKneeAngle_Frontal[landing : landing + 200]) - min(dat.RKneeAngle_Frontal[landing : landing + 200]))

                    # LEFT SIDE
                    if np.isnan(sum(dat.LKneeMoment_Frontal[landing : landing + 200])):
                        LankleInMom.append(np.nan)
                        LankleEvMom.append(np.nan)
                    else:
                        LankleInMom.append(max(dat.LAnkleMoment_Frontal[landing : landing + 200]))
                        LankleEvMom.append(min(dat.LAnkleMoment_Frontal[landing : landing + 200]))
                   
                    if np.isnan(sum(dat.LKneeMoment_Frontal[landing : landing + 200])):
                        LkneeABDMom.append(np.nan)
                        LkneeADDMom.append(np.nan)
                    else:
                        LkneeABDMom.append(min(dat.LKneeMoment_Frontal[landing : landing + 200]))
                        LkneeADDMom.append(max(dat.LKneeMoment_Frontal[landing : landing + 200]))
                        
                    if np.isnan(sum(dat.LKneeAngle_Frontal[landing : landing + 200])):
                        LkneeAbAdROM.append(np.nan)
                    else:
                        LkneeAbAdROM.append(max(dat.LKneeAngle_Frontal[landing : landing + 200]) - min(dat.LKneeAngle_Frontal[landing : landing + 200]))
                   
            for ind, landing in enumerate(landings2):                    
                    movements.append(tmpMove)
                    subName.append(tmpName)
                    tmpConfig.append(config)
                    order.append(forder)
                    plate.append('4')
                    
                    stabilization.append('NaN') # stabilizing only happened on plate2
                    sdFz.append('NaN')
                    
                    ###   ---- Contact Time ---- ##
                    ct.append((takeoffs2[ind] - landings2[ind])/frequency)
                    
                    
                    ###   ---- Pk Moments ---- ##
                    if np.isnan(sum(dat.RKneeMoment_Frontal[landing : landing + 200])):
                        RankleInMom.append(np.nan)
                        RankleEvMom.append(np.nan)
                    else:
                        RankleInMom.append(max(dat.RAnkleMoment_Frontal[landing : landing + 200]))
                        RankleEvMom.append(min(dat.RAnkleMoment_Frontal[landing : landing + 200]))
                   
                    if np.isnan(sum(dat.RKneeMoment_Frontal[landing : landing + 200])):
                        RkneeABDMom.append(np.nan)
                        RkneeADDMom.append(np.nan)
                    else:
                        RkneeABDMom.append(min(dat.RKneeMoment_Frontal[landing : landing + 200]))
                        RkneeADDMom.append(max(dat.RKneeMoment_Frontal[landing : landing + 200]))
                        
                    if np.isnan(sum(dat.RKneeAngle_Frontal[landing : landing + 200])):
                        RkneeAbAdROM.append(np.nan)
                    else:
                        RkneeAbAdROM.append(max(dat.RKneeAngle_Frontal[landing : landing + 200]) - min(dat.RKneeAngle_Frontal[landing : landing + 200]))

                    # LEFT SIDE
                    if np.isnan(sum(dat.LKneeMoment_Frontal[landing : landing + 200])):
                        LankleInMom.append(np.nan)
                        LankleEvMom.append(np.nan)
                    else:
                        LankleInMom.append(max(dat.LAnkleMoment_Frontal[landing : landing + 200]))
                        LankleEvMom.append(min(dat.LAnkleMoment_Frontal[landing : landing + 200]))
                   
                    if np.isnan(sum(dat.LKneeMoment_Frontal[landing : landing + 200])):
                        LkneeABDMom.append(np.nan)
                        LkneeADDMom.append(np.nan)
                    else:
                        LkneeABDMom.append(min(dat.LKneeMoment_Frontal[landing : landing + 200]))
                        LkneeADDMom.append(max(dat.LKneeMoment_Frontal[landing : landing + 200]))
                        
                    if np.isnan(sum(dat.LKneeAngle_Frontal[landing : landing + 200])):
                        LkneeAbAdROM.append(np.nan)
                    else:
                        LkneeAbAdROM.append(max(dat.LKneeAngle_Frontal[landing : landing + 200]) - min(dat.LKneeAngle_Frontal[landing : landing + 200]))
           

 



outcomes = pd.DataFrame({'Subject':list(subName), 'Config': list(tmpConfig), 'Order': list(order), 'Movement':list(movements), 'FP':list(plate),
                         'StabTime': list(stabilization), 'sdFz':list(sdFz), 'ContactTime': list(ct),
                          'RankleEvMom':list(RankleEvMom), 'RankleInMom':list(RankleInMom),  'RkneeADDMom': list(RkneeADDMom), 
                          'RkneeABDMom':list(RkneeABDMom), 'RkneeAbAdROM':list(RkneeAbAdROM),
                          'LankleEvMom':list(LankleEvMom), 'LankleInMom':list(LankleInMom),  'LkneeADDMom': list(LkneeADDMom), 
                          'LkneeABDMom':list(LkneeABDMom), 'LkneeAbAdROM':list(LkneeAbAdROM)})


if save_on == 1 and data_check < 2:
    # Note: written fresh each run, never appended. Appending duplicates
    # every row when a study is re-processed after more data is collected.
    outcomes.to_csv(fPath + '0_OGHike.csv',header=True,index=False)


