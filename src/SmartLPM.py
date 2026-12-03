"""    
This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program. If not, see <https://www.gnu.org/licenses/>.
"""

import sys, os, csv, copy, math
from datetime import datetime

from PySide6.QtWidgets import (
    QWidget, QMainWindow, QMenuBar, QMenu, QPushButton, QDoubleSpinBox, 
    QVBoxLayout, QHBoxLayout, QLabel, QGridLayout, QComboBox, QLineEdit, 
    QGroupBox, QSpinBox, QApplication, QSlider, QFileDialog, QLayout, QCheckBox
)
from PySide6.QtCore import Qt, QUrl, Signal, QEventLoop, Slot
from PySide6.QtGui import QDesktopServices, QIcon, QAction

import numpy as np
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from colorhandling import ColorHandler
from lpmInterface import VirtualDevice, SensorDevice, PowerMeter, MeasurementManager
from lpmParser import DataObject
from customGUI import Aesthetics, ListSelect, PushPopList, InputBox, FileAccessWidgt
from fileInterface import TSVAccess

from collections import defaultdict
from math import sqrt

class DataCanvas(FigureCanvasQTAgg):
    newThresholdByClick = Signal(float)

    def __init__(self, reactToScroll, parent=None, width=5, height=4, dpi=100):
        fig = Figure(figsize=(width, height), dpi=dpi, layout='constrained')
        self.axes = fig.add_subplot(111, facecolor='black')        
        super(DataCanvas, self).__init__(fig)
        self.dataMax = []
        self.dataMin = []
        self.scalingFactor = 1 # Correction factor can put data out of scale
        self.reactToScroll = reactToScroll

        print(self.reactToScroll)

        if self.reactToScroll:
            # Some mouse magic here on the plot
            # we will connect mouse events for the data plot only
            self.scroll_cid = self.mpl_connect('scroll_event', self.onScroll)
            self.click_cid = self.mpl_connect('button_press_event', self.onClick)
        else:
            self.scroll_cid = None
            self.click_cid = None

    def setScalingFactor(self, scalingFactor):
        self.scalingFactor = scalingFactor

    def linkSlider(self, sliderHandle):
        self.slider = sliderHandle
        
    def redraw(self,xData,yData, clearBefore):
        if clearBefore:
            self.axes.clear()
        for ind in range(len(yData)):
            if ind == 0:
                self.axes.plot(xData,yData[ind],'white')
            else:
                self.axes.plot(xData,yData[ind],color='gray', linestyle='dashed')

        self.dataMax = max(yData[0][:]) * self.scalingFactor
        self.dataMin = min(yData[0][:])
        #self.draw()

        # Use nan-aware operations if your data may contain NaN values.
        self.dataMax = np.nanmax(yData[0]) * self.scalingFactor
        self.dataMin = np.nanmin(yData[0])

        # Guard against an invalid or zero upper bound.
        if not np.isfinite(self.dataMax) or self.dataMax <= 0:
            self.dataMax = 1.0

        # Enforce the desired visible range.
        self.axes.set_autoscaley_on(False)
        self.axes.set_ylim(0, self.dataMax)

        self.draw()






    def drawOnTop(self, xData, yData, plotColor, connectedLines):
        for wavelength in range(len(yData)):
            if connectedLines:
                self.axes.plot(
                    xData,
                    yData[wavelength],
                    color=plotColor,
                    zorder=10,       # explicitly above ordinary lines
                )
            else:
                self.axes.plot(
                    xData,
                    yData[wavelength],
                    color=plotColor,
                    marker=".",
                    linestyle="",
                    zorder=10,
                )    

    def addSinglePlot(self,xData,yData, plotColor):
        self.axes.plot(xData,yData,color=plotColor)        
        self.draw()

    def onScroll(self, event):
        # Get current Y limits
        currentYlim = self.axes.get_ylim()
        lowerLimit, upperLimit = currentYlim

        zoomFactor = 0.1 

        # Check the direction of the scroll
        if event.button == 'down':
            # Zoom in
            y_value = event.ydata
            newLowerLimit = y_value - (y_value - lowerLimit) * (1 - zoomFactor)
            newUpperLimit = y_value + (upperLimit - y_value) * (1 - zoomFactor)

        elif event.button == 'up':
            # Zoom out
            y_value = event.ydata
            newLowerLimit = y_value - (y_value - lowerLimit) * (1 + zoomFactor)
            newUpperLimit = y_value + (upperLimit - y_value) * (1 + zoomFactor)

        # Set new Y limits
        self.axes.set_ylim(newLowerLimit, newUpperLimit)        
        self.draw()

    def zoomDataView(self, zoomFactor):
        # Get current Y limits
        currentYlim = self.axes.get_ylim()
        lowerLimit, upperLimit = currentYlim

        _, currYLim = self.axes.get_ylim()
        newUpperLimit = currYLim * zoomFactor

        # Set new Y limits
        self.axes.set_ylim(0, newUpperLimit)        
        self.draw()


    def onClick(self, event):
        # Check if the click is within the axes        

        if event.inaxes is not None:

            if event.button == 1:  # Left mouse button
                # Get the Y value at the clicked position
                clickedValue = event.ydata
                print(f"Power value at clicked position: {clickedValue}")
                
                self.newThresholdByClick.emit(clickedValue)

            elif event.button == 3:  # Right mouse button
                # Reset zoom
                print(self.dataMax)
                if self.dataMax.size > 0:
                    self.axes.set_ylim(0, self.dataMax)
                    self.draw()
        else:
            print("Clicked outside the axes.")

class DataSignature():

    def __init__(self):        
        self.signature = []
        self.signatureString = []
        
    def calculateColors(self, wavelengths):
        # To define how wavelengths will be represented later
        self.Red   = []
        self.Green = []
        self.Blue  = []
        for wavelength in wavelengths:        
            RL, GL, BL = ColorHandler.waveLengthToRGB(wavelength)            
            self.Red.append(RL)
            self.Green.append(GL)
            self.Blue.append(BL)
    
    @staticmethod
    def stringOrList2Array(inputData):
        
        if isinstance(inputData, str):
            inputData = inputData.strip('[]')
            array = [elem.strip() for elem in inputData.split(',') if elem]
            return array
        if isinstance(inputData, list):
            if len(inputData) == 1:        
                return [int(inputData[0])]  # Convert the single element to a string in a list
            elif len(inputData) > 1:                            
                return [int(elem) for elem in inputData]  # Convert each element to a string

    def calculateSignature(self):
        # The full signature consists in power and color setting blocks concatenated

        self.calculateColors(self.wavelengths)

        setPowerArray = self.stringOrList2Array(self.setPowers)
        wavelengthArray = self.stringOrList2Array(self.wavelengths)

        self.powerSettingCount = len(setPowerArray)
        self.wavelengthCount   = len(wavelengthArray)

        # Number of data points to be acquired
        print("self.duration"+str(self.duration))
        print("self.measurementInterval"+str(self.measurementInterval))

        self.readoutCount = int((self.duration / self.measurementInterval))

        # The signature initialization works equally for both cases:
        self.signature  = np.zeros((self.wavelengthCount,self.readoutCount))

        # A block consits in the set of pulses and pauses covering all the 
        # desired cases once. Blocks can be repeated it duration allows        
        blocks = int(self.numberOfCycles)

        # Block duration
        blockDuration = (self.duration - self.signaturePause) / self.numberOfCycles
        pulsesPerBlock = self.powerSettingCount * self.wavelengthCount

        # For every block we'll assign as many pauses as pulses. Only at the end, 
        # after all blocks are assembled we will add an initial idle cycle
        idleCycleCountPerBlock = pulsesPerBlock
        totalIdleTimePerBlock = idleCycleCountPerBlock * self.signaturePause
        measurementTimePerBlock = blockDuration - totalIdleTimePerBlock        
        self.runingTimePerPulse = measurementTimePerBlock/pulsesPerBlock

        dataPointsPerPulse = int((self.runingTimePerPulse) / self.measurementInterval)
        idlePointsPerPulse = int(self.signaturePause / self.measurementInterval)

        overallPulseShift = idlePointsPerPulse  # Start after one idle cycle

        print(setPowerArray)
        print(self.wavelengths)
        print("self.powerSettingCount: "+str(self.powerSettingCount))
        print("self.wavelengthCount: "+str(self.wavelengthCount))
        print("self.readoutCount: "+str(self.readoutCount))        
        print("number of cycles:" +str(self.numberOfCycles))
        print("pulsesPerBlock: "+str(pulsesPerBlock))
        print("idleCycleCountPerBlock: "+str(idleCycleCountPerBlock))
        print("totalIdleTimePerBlock: "+str(totalIdleTimePerBlock))
        print("measurementTimePerBlock: "+str(measurementTimePerBlock))
        print("self.runingTimePerPulse:"+str(self.runingTimePerPulse))

        
        if self.order == 'LP':
            # Powers first
            
            placeholder = []
            
            # the placeholder defines the signature to repeat for every
            for setPowerInd in range(self.powerSettingCount):

                for readout in range(dataPointsPerPulse):
                    placeholder.append(setPowerArray[setPowerInd])
                    
                for readout in range(idlePointsPerPulse):
                    placeholder.append(0)

            lblk = self.wavelengthCount*len(placeholder)
            blockSignature = np.zeros((self.wavelengthCount, lblk))

            #print("self.wavelengthCount: "+str(self.wavelengthCount))
            #print("Size of the blockSignature: ")

            # For each wavelegth indices start with an offset
            for wavelengthInd in range(self.wavelengthCount):
                indexZero = wavelengthInd * len(placeholder)
                blockSignature[wavelengthInd, indexZero:indexZero+len(placeholder)] = placeholder

            # repeat the full process for evey block
            for block in range(blocks):
                for wavelengthInd in range(self.wavelengthCount):
                    self.signature[wavelengthInd, block*lblk+overallPulseShift:(block+1)*lblk+overallPulseShift] = blockSignature[wavelengthInd, :]
            
            self.signatureString = str(dataPointsPerPulse)+'T'+str(self.powerSettingCount)+'P'+str(self.wavelengthCount)+'L'

        if self.order == 'PL':
            # Wavelengths first
            
            # Each pulse:
            PulselLen = dataPointsPerPulse + idlePointsPerPulse
            # One pulse per wavelength
            wavelengthSetLen = self.wavelengthCount*PulselLen
            miniblockSignature = np.zeros((self.wavelengthCount, wavelengthSetLen))

            for wavelengthInd in range(self.wavelengthCount):
                start = wavelengthInd * PulselLen
                end   = (wavelengthInd+1) * PulselLen
                for readout in range(start,end):
                    if readout - start < dataPointsPerPulse:
                        miniblockSignature[wavelengthInd,readout] = 1
                        
            lblk = wavelengthSetLen * self.powerSettingCount
            for setPowerInd in range(self.powerSettingCount):
                startP = overallPulseShift  + setPowerInd       * wavelengthSetLen 
                endP   = overallPulseShift  + (setPowerInd + 1) * wavelengthSetLen                
                self.signature[:, startP:endP] = self.setPowers[setPowerInd]*miniblockSignature
                
            for block in range(blocks):
                start = block * lblk
                end   = (block+1) * lblk
                if (end < self.readoutCount):
                    self.signature[:, start:end] = self.signature[:, 0:lblk]
            
            self.signatureString = str(dataPointsPerPulse)+'T'+str(self.wavelengthCount)+'L'+str(self.powerSettingCount)+'P'
            self.structuredData = np.zeros((self.readoutCount, self.wavelengthCount,  self.powerSettingCount))


        #print(len(self.duration / range(len(self.signature[0,:]))))
        num_points = len(self.signature[0, :])
        print(self.duration / num_points)

    def setParameters(self, wavelengths, setPowers, numberOfCycles, measurementInterval, sampleRate, transientWindowms, duration, signaturePause, order):
        self.wavelengths = wavelengths
        self.setPowers   = setPowers
        self.numberOfCycles = numberOfCycles
        self.measurementInterval = measurementInterval
        self.sampleRate = sampleRate
        self.transientWindowms = transientWindowms
        self.duration = duration
        self.signaturePause = signaturePause
        self.order = order

class CalibrationWindow(QWidget):
    # Accessory window for the interactive calibration of the measurements

    def __init__(self, testMode, listedWavelengths, effect1, effect2):
        super().__init__()
        self.setWindowIcon(QIcon(os.path.dirname(__file__)+"/Resource/logo.png"))

        self.calibrationFactors = [] 
        self.function1 = effect1
        self.function2 = effect2
        self.testMode = testMode 
        self.calibrationWavelengths = ['empty']
        self.setWavelength = listedWavelengths
        self.setWindowTitle("Measurement calibration")
        layout = QGridLayout()

        # Widgets
        self.wavelengthTag = QLabel("wavelengths [nm]:")
        self.lambdaDisplay = QLineEdit(self)
        self.lambdaDisplay.setText(str(self.setWavelength))

        self.setWavelengthSel = ListSelect('Select set wavelength', self.calibrationWavelengths,
                                           self.calibrationWavelengths, self.setCentralWavelength)
        self.startCalibrationBtn = QPushButton("get \u03BB factors \n(measured)", self)        
        self.startCalibrationBtn.clicked.connect(self.function1)

        self.calibrateFromSensor = QPushButton("get \u03BB factors \n(sensor calibration)", self)
        self.calibrateFromSensor.clicked.connect(self.function2)

        self.updateList()
        
        layout.addWidget(self.wavelengthTag, 0,0)
        layout.addWidget(self.lambdaDisplay, 1,0)

        layout.addWidget(self.setWavelengthSel, 2,0)
        layout.addWidget(self.startCalibrationBtn, 1,1)
        layout.addWidget(self.calibrateFromSensor, 2,1)
        self.setLayout(layout)

    def closeEvent(self, event):
        return self.setWavelength, self.calibrationFactors

    def setCentralWavelength(self):        
        print(self.setWavelengthSel.currChoice)
        self.setWavelength = self.setWavelengthSel.currChoice

    def updateList(self):
        # Updates the list for selecting a central wavelength
        #self.calibrationWavelengths = self.calibrationWidget.list
        self.calibrationWavelengths = self.setWavelength
        self.setWavelengthSel.choices = self.calibrationWavelengths
        self.setWavelengthSel.listDisplay.clear()
        items = []
        for element in self.calibrationWavelengths:
            items.append(str(element))
            print(items)
        self.setWavelengthSel.listDisplay.addItems(items)
        self.setWavelengthSel.listDisplay.setCurrentIndex(len(self.setWavelengthSel.choices)-1)

class MetadataWindow(QWidget):
    closed = Signal(str, str)
    # Accessory window for the interactive calibration of the measurements

    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon(os.path.dirname(__file__)+"/Resource/logo.png"))

        self.lightSourceModel = ""
        self.lightSourceUnit = ""
        self.setWindowTitle("Light source information")
        self.layout = QGridLayout()

        # Widgets
        self.modelLbl = QLabel('Light source (brand, model etc.):')
        self.unitLbl  = QLabel('Unique identifier (S/N, etc.):')

        self.modelInput = QLineEdit(self)
        self.modelInput.textChanged.connect(self.setModel)
        
        self.unitInput = QLineEdit(self)
        self.unitInput.textChanged.connect(self.setUnit)

        self.CloseBtn = QPushButton("close", self)
        self.CloseBtn.clicked.connect(self.close)

        self.layout.addWidget(self.modelLbl, 0,0)
        self.layout.addWidget(self.unitLbl,  1,0)
        self.layout.addWidget(self.modelInput, 0,1)
        self.layout.addWidget(self.unitInput,  1,1)
        self.layout.addWidget(self.CloseBtn,   2,1)

        self.setLayout(self.layout)

    def setModel(self, textStr):
        self.lightSourceModel = textStr

    def setUnit(self, textStr):
        self.lightSourceUnit = textStr

    def closeEvent(self, event):
        self.closed.emit(self.lightSourceModel, self.lightSourceUnit)

class programGUI(QMainWindow):
    # Main program window

    def __init__(self, testMode, *args, **kwargs):

        super(programGUI, self).__init__(*args, **kwargs)
        
        # Initialization
        self.testMode = testMode
        self.splitByPower = False
        if self.testMode == True:
            PMUSB = VirtualDevice()
        else:
            PMUSB = SensorDevice()
        
        self.device = PowerMeter(PMUSB)        
        self.acquiringNow = False        
        self.fieldNames = [
            "wavelengths",
            "setPowers",
            "duration",
            "numberOfCycles",
            "measurementInterval",
            "sampleRate",
            "transientWindowms",
            "signaturePause",
            "order",
            "dataSavePath",
            "lightSourceModel",
            "lightSourceIdentifier"]
        
        self.settingsFilePath = 'C:/ProgramData/SmartLPM/Config'
        self.configFile = "defaultProcess.tsv"

        self.data = DataObject()

        self.wavelengths = []
        self.setPowers   = []
        self.calibrationFactors = []
        self.calibratedWavelengths = []
        self.calibrationConsistency = False #True when calibrated wavelengths match the ones listed for measurement
        self.refWavelength = []
        self.lightSourceModel = ""
        self.lightSourceIdentifier = ""


        self.realTimePowers = []

        # How to handle plots: automatic 
        # reassignment and correction 
        self.dynReassignment = False
        self.dynCorrection   = False
        
        self.dataWasReassigned   = False
        self.dataWasRecalibrated = False

        self.policy = 'blind'       
        self.signature = DataSignature()

        # Looking good is important!
        self.setWindowIcon(QIcon(os.path.dirname(__file__)+"/Resource/logo.png"))
        
        if testMode == True:
            self.setWindowTitle("QUAREP Semiautomatic Light Power Measurement (test mode)")
        else:
            self.setWindowTitle("QUAREP Semiautomatic Light Power Measurement ")

        self.resize(1000, 700)

        self.timeStamps = np.array([])
        self.powerDataValues = np.array([])
        self.acquiredData = np.array(())

        self.dataLength = len(self.acquiredData)
        self.thresholdLine = np.zeros(self.dataLength)
                     
        # Setup panel .....................................................
        # Here experiments will be configured: Wavelength list, type
        # order of the measurements and time intervals
        # .................................................................
        self.SetupPanel = QWidget(self)

        self.SetupPanel.setObjectName("SetupPanel")

        self.SetupPanelLayout = QGridLayout()
        
        self.SetupPanel.setLayout(self.SetupPanelLayout)

        self.inputBoxesLayout = QGridLayout()
        self.selectorLayout  = QGridLayout()
        self.metadataFieldLayout = QGridLayout()

        self.setupPanelTitle = QLabel("Setup acquisition")
        self.setupPanelTitle.setStyleSheet(Aesthetics.titleBar)

        self.durationInput = InputBox('Duration','s', self.updateDurationAndReplot)
        self.cycleCountInput = InputBox('Number of cycles','#', self.updateCyclesAndReplot)

        self.measurementIntervalInput = InputBox('Acquisition interval','s', self.updateAcquisitionRateAndReplot)        
        self.sampleRateInput = InputBox('sample rate','Hz', self.updatesampleRateAndReplot)
        self.transientWindowInput = InputBox('transient window','ms', self.updateTransientWindowAndReplot)        
        self.signaturePauseInput = InputBox('signature pause','s', self.updateSignaturePauseAndReplot)    

        # Order selection ...........        
        self.orderChoices     = ['LP', 'PL']
        self.orderChoiceNames = ['wavelengths(powers)', 'powers(wavelengths)']
        self.orderSettingWidget = ListSelect('Acquisition sequence', self.orderChoices, self.orderChoiceNames, self.updateOrderAndReplot)
        self.orderSettingWidget.listDisplay.setFixedWidth(200)
        # Wavelength & power setting ...........
        self.wavelengthWidget = PushPopList('wavelengths:','nm', self.updateWavelengthsAndReplot)        
        self.powerSettingWidget = PushPopList('power setting:','%', self.updatePowersAndReplot)
        
        self.setupFileWdgt = FileAccessWidgt(
            'Process file', 
            self.settingsFilePath, 
            "Setup files (*.csv *tsv *.txt)", 
            self.setupFromFile, 
            self.saveSetupToFile,
            "select_files"
            )

        for box in [self.durationInput, self.cycleCountInput, self.sampleRateInput, 
                    self.transientWindowInput, self.signaturePauseInput,self.measurementIntervalInput]:
            box.layout.setSpacing(20)
            box.titleLbl.setFixedWidth(120)
            box.inputEdit.setFixedWidth(70)
        
        self.orderSettingWidget.setFixedWidth(350)
        for widget in [self.wavelengthWidget, self.powerSettingWidget]:            
            widget.setFixedWidth(350)
            widget.combo_box.setFixedWidth(50)
            widget.addButton.setFixedWidth(60)
            widget.deleteButton.setFixedWidth(60)
            widget.inputBox.setFixedWidth(70)
            widget.showList.setFixedWidth(200)

        # Input metadata        
        self.metadataBtn = QPushButton('set light source information', self)
        self.metadataBox = QLineEdit(self)
        self.metadataBox.setReadOnly(True)
        self.metadataBtn.clicked.connect(self.openMetadataWindow)
        self.metadataFieldLayout.addWidget(self.metadataBtn,0,0)
        self.metadataFieldLayout.addWidget(self.metadataBox,0,1)


        # Figure placeholder for signature schemes:        
        reactToScroll = False
        self.SignatureCanvas = DataCanvas(reactToScroll)

        # To initialize the widgets and data ignature from a file
        self.setupFromFile(self.configFile)
        self.defaultDataPath = self.dataSavePath
                
        # The elements on the panel
        titleSpanH = 1
        titleSpanV = 2
        settingSpanH = 1
        settingSpanV = 1
        graphRowSpan = 4
        graphColSpan = 2

        self.SetupPanelLayout.addWidget(self.setupPanelTitle, 0,0, titleSpanH, titleSpanV)
        
        self.inputBoxesLayout.addWidget(self.durationInput, 0,0)
        self.inputBoxesLayout.addWidget(self.cycleCountInput, 1,0)
        
        self.inputBoxesLayout.addWidget(self.measurementIntervalInput, 2,0)
        self.inputBoxesLayout.addWidget(self.sampleRateInput, 3,0)        

        self.inputBoxesLayout.addWidget(self.transientWindowInput, 4,0)
        self.inputBoxesLayout.addWidget(self.signaturePauseInput, 5,0)
                
        self.selectorLayout.addWidget(self.orderSettingWidget,0,0,settingSpanV,settingSpanH)
        self.selectorLayout.addWidget(self.wavelengthWidget,1,0,settingSpanV,settingSpanH)
        self.selectorLayout.addWidget(self.powerSettingWidget,2,0,settingSpanV,settingSpanH)

        self.SetupPanelLayout.addLayout(self.selectorLayout,1,0,4,1)
        self.SetupPanelLayout.addLayout(self.inputBoxesLayout,1,1,4,1)
        self.SetupPanelLayout.addLayout(self.metadataFieldLayout,5,0,4,2)
        self.SetupPanelLayout.addWidget(self.SignatureCanvas,1,2,graphRowSpan,graphColSpan)
        self.SetupPanelLayout.addWidget(self.setupFileWdgt,5,2,graphRowSpan,graphColSpan)

        # Data panel .......................................................
        # The plots will be shown here together with the threshold interface 
        # for peak assignation. Older data can be loaded here for comparison.        
        # .................................................................

        self.DataPanel = QWidget(self)
        self.DataPanelLayout = QGridLayout()
        self.DataPanel.setLayout(self.DataPanelLayout)

        self.DataControlsLayout = QGridLayout()

        self.DataPanelTitle   = QLabel("Acquired data")
        self.DataPanelTitle.setStyleSheet(Aesthetics.titleBar)
        
        # Figure placeholder for data:
        reactToScroll = True
        self.DataCanvas = DataCanvas(reactToScroll, width=5, height=4, dpi=100)
        # The line below connects the two mechanisms to set the threshold
        self.DataCanvas.newThresholdByClick.connect(self.setNewThresholdValue)

        # Data files
        self.dataFileWdgt = FileAccessWidgt(
            'Data file', 
            self.defaultDataPath, 
            "Data files (*.csv *tsv *.txt)", 
            self.selectDataFile, 
            self.saveAndUpdatePath,
            "select_folders"
        )

        # Threshold slider
        self.ThresholdSlider = QSlider()
        self.ThresholdSliderSteps = 100
                        
        if self.acquiredData.size>0:
            self.minPowserMeasured = min(self.acquiredData[1])
            self.maxPowserMeasured = max(self.acquiredData[1])
            
            self.ThresholdSlider.setMinimum(0)
            self.ThresholdSlider.setMaximum(self.ThresholdSliderSteps)
            self.ThresholdSlider.setSingleStep(1)

        self.ThresholdSlider.valueChanged.connect(self.thresholdChanged)
        self.ThresholdSlider.sliderMoved.connect(self.thresholdChanged)

        # "Calibrate process" ..............................................

        self.calibrationTitle = QLabel("Find device conversion factors")
        self.startCalibrationBtn = QPushButton('get \u03BB factors', self)
        self.startCalibrationBtn.setFixedSize(100, 30)
        self.displayCalibCoefs   = QLineEdit(self)
        self.displayCalibCoefs.setPlaceholderText("uncalibrated")
        self.displayCalibCoefs.setFixedWidth(150)
        self.displayCalibWvlts   = QLineEdit(self)
        self.displayCalibWvlts.setPlaceholderText("uncalibrated")
        self.displayCalibWvlts.setFixedWidth(150)

        self.wavelengthTag = QLabel("wavelengths:")
        self.correctionTag = QLabel("corrections:")

        # "Reassign" button ................................................
        self.reassignmentTitle = QLabel("Apply data signature")
        self.reassignBtn = QPushButton("Reassign", self)
        self.reassignBtn.setFixedSize(100, 30)

        self.startCalibrationBtn.clicked.connect(self.openCalibrationWindow)
        self.reassignBtn.clicked.connect(self.reassignData)

        # Dynamic reassignment .....................................        
        self.dynReasChk = QCheckBox("reassign dynamically")
        if self.dynReassignment == True:
            self.dynReasChk.setChecked(True)
        else:
            self.dynReasChk.setChecked(False)

        self.dynReasChk.stateChanged.connect(self.toggleDynamicReassignment)

        # Dynamic calibration .....................................        
        self.dynCalChk = QCheckBox("apply corrections")
        if self.dynCorrection == True:
            self.dynCalChk.setChecked(True)
        else:
            self.dynCalChk.setChecked(False)

        self.dynCalChk.stateChanged.connect(self.toggleDynamicCorrection)

        self.toggleCheckEnable(self.dynCalChk, "off")
        

        # Split files by power .....................................
        self.splitByPowerCheck = QCheckBox("split data by power")
        if self.splitByPower == True:
            self.splitByPowerCheck.setChecked(True)
        else:
            self.splitByPowerCheck.setChecked(False)
        
        self.splitByPowerCheck.stateChanged.connect(self.togglePowerSplit)

        # All elements into panel
        dataplotSpanV = 1
        dataplotSpanH = 2
        
        self.DataControlsLayout.addWidget(self.reassignmentTitle, 0,0,1,2)
        self.DataControlsLayout.addWidget(self.reassignBtn,1,0)
        self.DataControlsLayout.addWidget(self.dynReasChk,1,1)

        self.DataControlsLayout.addWidget(self.calibrationTitle, 2,0,1,2)
        self.DataControlsLayout.addWidget(self.startCalibrationBtn,3,0)
        self.DataControlsLayout.addWidget(self.dynCalChk,3,1)

        self.DataControlsLayout.addWidget(self.wavelengthTag, 4,0)
        self.DataControlsLayout.addWidget(self.displayCalibWvlts,4,1)
        self.DataControlsLayout.addWidget(self.correctionTag,5,0)                
        self.DataControlsLayout.addWidget(self.displayCalibCoefs,5,1)
        
        titleSpanV = 2
        dataplotSpanH = 3
        dataplotSpanV = 2
        self.DataPanelLayout.addWidget(self.DataPanelTitle, 0,0, titleSpanH, titleSpanV)
        self.DataPanelLayout.addLayout(self.DataControlsLayout,1,0)
        self.DataPanelLayout.addWidget(self.ThresholdSlider,0,4, dataplotSpanV , 1)
        self.DataPanelLayout.addWidget(self.DataCanvas,0,1,dataplotSpanV,dataplotSpanH)
        self.DataPanelLayout.addWidget(self.dataFileWdgt,2,1,dataplotSpanV,dataplotSpanH)
        self.DataPanelLayout.addWidget(self.splitByPowerCheck,4,3, alignment=Qt.AlignRight)

        self.DataCanvas.draw()        
        
        # Execution panel .................................................
        self.ExecPanelTitle   = QLabel("Get data")
        self.ExecPanelTitle.setStyleSheet(Aesthetics.titleBar)        

        self.ExecPanel = QWidget(self)
        self.ExecPanelLayout = QGridLayout()
        self.ExecPanel.setLayout(self.ExecPanelLayout)

        # Reference wavelength setelctor
        wlChoices = []
        for wavelength in self.wavelengths:
            wlChoices.append(str(wavelength))
        self.refWavelthInput = ListSelect('Reference Wavelength [nm]', self.wavelengths, wlChoices, self.checkConsistency)
        self.refWavelthInput.layout.setSpacing(20)                

        # "Start button" ..................................................
        self.StartButton = QPushButton("Acquire now", self)
        self.StartButton.setFixedSize(100, 30)
                
        # Add elements to the panel
        self.ExecPanelLayout.addWidget(self.ExecPanelTitle,0,0, titleSpanH, titleSpanV)
        self.ExecPanelLayout.addWidget(self.refWavelthInput, 0,2)
        self.ExecPanelLayout.addWidget(self.StartButton,0,4)

        self.StartButton.clicked.connect(self.startStop)

        # Central widget ..................................................
        # All window panels will be nested underneath
        # .................................................................

        self.central_widget = QWidget(self)        
                
        # Layout 
        self.central_layout  = QGridLayout()
        self.central_widget.setLayout(self.central_layout)
        self.setCentralWidget(self.central_widget)   
        for currPanel in [self.SetupPanel, self.DataPanel, self.ExecPanel]:
            currPanel.setStyleSheet(Aesthetics.panels)

        self.central_layout.addWidget(self.SetupPanel,0,0)
        self.central_layout.addWidget(self.DataPanel, 1,0)
        self.central_layout.addWidget(self.ExecPanel, 2,0)

    def saveAndUpdatePath(self, dataSavePath):
        # Ensures that the data path chosen by the user gets
        # saved for the next session(s)
        self.defaultDataPath = self.saveDataFile(dataSavePath)
        TSVAccess.overwriteFieldValueTSV('dataSavePath', self.defaultDataPath, 
            os.path.join(self.settingsFilePath,self.configFile)
            )

    def checkConsistency(self):
        if self.wavelengths == self.calibratedWavelengths:
            print('Calibration wavelengths match the ones listed for measurement.')
            self.calibrationConsistency = True            
        else:
            print('Consistency check failed. Please check the wavelength lists.')
            self.calibrationConsistency = False
            
    def toggleCheckEnable(self, box, arg):
        if arg == 'off':
            if box.isEnabled():
                box.setEnabled(False)
        elif arg == 'on':
            if not box.isEnabled():
                box.setEnabled(True)

    def selectorEnable(self, combo, message):
        combo.listDisplay.setEnabled(True)
        combo.titleWdgt.setText(message)

    def selectorDisable(self, combo, message):
        combo.listDisplay.setEnabled(False)
        combo.titleWdgt.setText(message)

    # Some widgets are enabled only when necessary conditions are met

    def buttonEnable(self, button, message):
        # Enabling the button
        button.setEnabled(True)
        button.setToolTip(message)
        #button.setStyleSheet(Aesthetics.buttons)

    def buttonDisable(self, button, message):
        # Disabling the button:        
        button.setEnabled(False)
        button.setToolTip(message)
        #button.setStyleSheet(Aesthetics.buttonsDisabled)

    def toggleButtonEnable(self, button, message):
        if button.isEnabled():
            # Disabling the button:        
            button.setEnabled(False)
            button.setToolTip(message)
            #button.setStyleSheet(Aesthetics.buttonsDisabled)
        else:
            # Enabling the button
            button.setEnabled(True)
            button.setToolTip(message)
            #button.setStyleSheet(Aesthetics.buttons)

    def toggleDynamicCorrection(self):
        self.checkConsistency()
        if self.dynCalChk.isChecked():
            if self.device.isCalibrated and self.calibrationConsistency:
                self.dynCorrection = True
                self.selectorDisable(self.refWavelthInput, "Fixed by calibration")
                self.buttonEnable(self.StartButton, "Acquisition with correction")
            else:
                self.buttonDisable(self.StartButton, "Inconsistent calibration")
        else:
            if self.device.isCalibrated:
                self.dynCorrection = False
                self.selectorEnable(self.refWavelthInput, "Reference Wavelength [nm]")
                self.buttonEnable(self.StartButton, "Acquisition without correction")

        print('dynamic correction set to ' + str(self.dynCorrection))
        
    def togglePowerSplit(self):
        if self.splitByPowerCheck.isChecked():            
            self.splitByPower = True
            print('Files will be split by power')
        else:
            self.splitByPower = False
            print('Power ramps will be combined in linearity plots')

    def toggleDynamicReassignment(self):
        if self.dynReasChk.isChecked():
            self.setNewThresholdValue(self.data.setThreshold)
            self.dynReassignment = True
            self.dataWasReassigned = True
        else:
            self.dynReassignment = False
            self.dataWasReassigned = False
        print('dynamic reassignment set to ' + str(self.dynReassignment))
    
    def onCalibrationAvailable(self, table):        
        self.calibrationTable = table
        self.calibratedWavelengths = self.CalibrationWindow.calibrationWavelengths
        self.displayCalibWvlts.setText(str(self.CalibrationWindow.calibrationWavelengths))

        CorrectionStr = ""
        for factor in self.calibrationTable:
            CorrectionStr = CorrectionStr + str(round(factor,4))+","
        self.displayCalibCoefs.setText("["+CorrectionStr[:-1]+"]")
        
        if len(self.device.calibrationTable) == len(self.wavelengths):
            if self.device.isCalibrated == True:
                self.enableCalibratedAcquisition()
                try:
                    self.CalibrationWindow.close()
                except:
                    print("Window already closed")

        self.selectorDisable(self.refWavelthInput, "Fixed by calibration")
        self.calibrationFactors = self.calibrationTable
        self.DataCanvas.setScalingFactor(max(self.calibrationFactors)* 1.1)

    def loadCalibrationFromSensor(self):
        # Here we read the calibration table from the power meter directly
        print("Setting up conversions from the sensor\'s internal calibration")
        
        self.device.calibrationReady.connect(self.onCalibrationAvailable)
        self.device.calilbrateFromResponsivities(
            self.CalibrationWindow.calibrationWavelengths, 
            self.CalibrationWindow.setWavelength
        )

    def runCalibration(self):

        self.device.calibrationReady.connect(self.onCalibrationAvailable)

        print('passing ',self.CalibrationWindow.setWavelength)
        
        if self.testMode == True:
            self.device.runCalibrationLoop(
                self.CalibrationWindow.calibrationWavelengths, 
                self.CalibrationWindow.setWavelength,'test')
        else:
            self.device.runCalibrationLoop(
                self.CalibrationWindow.calibrationWavelengths, 
                self.CalibrationWindow.setWavelength,'system')
        
        print('Calibration factors, main function: ', str(self.calibrationTable))
        print('Calibration wavelengths, main function: ', str(self.calibratedWavelengths))

    def enableCalibratedAcquisition(self):        

        self.toggleCheckEnable(self.dynCalChk, "on")
        print('self.referenceWavelth: ' + str(self.device.referenceWavelength))
        self.refWavelthInput.listDisplay.setCurrentText(str(self.device.referenceWavelength))
        self.refWavelthInput.titleWdgt.setText("Central wavelength [nm]")
        

    def assignCurrPoint(self, currElementInd, currPulse, indL, indP, currentPower):
        # Classifies the last measurement according to the predicted wavelength / set power 
        # combination for the currect pulse
        if currentPower <= self.data.setThreshold:
            # Apply threshold
            currentPower = 0
        else:
            # Value above threshold -> has to be classified
            # We exclude currElementInd == 0 to make sure that our data series starts at 0 power
            # i.e. not in the middle of a pulse
            if (currElementInd > 0) and (np.all(self.reassignedData[currElementInd,:] == 0)) :
                # A new pulse starts
                currPulse = currPulse + 1
                if currPulse == 0:
                    indL = 0
                    indP = 0
                elif currPulse > 0:
                    if self.order == 'PL':
                        if indL < self.signature.wavelengthCount-1:
                            indL = indL+1
                        else:
                            indL = 0
                            if indP < self.signature.powerSettingCount-1:
                                indP = indP+1
                            else:
                                indP = 0
                    elif self.order == 'LP':
                        if indP < self.signature.powerSettingCount-1:
                            indP = indP+1
                        else:
                            indP = 0
                            if indL < self.signature.wavelengthCount-1:
                                indL = indL+1                            
                            else:
                                indL = 0


        currElementInd = currElementInd+1
        self.structuredData[currElementInd,indL,indP] = currentPower
        self.reassignedData[currElementInd,indL] = currentPower

        self.pointers[currElementInd, :] = [indL,indP]

        print('pulse: ', currPulse, 
                'wavelength: ', self.wavelengths[indL], 
                'set power: ',self.setPowers[indP],
                '-> data[' + str(indL)+ ',' + str(indP) + ']' )

        return currElementInd, currPulse, indL, indP

    def filterTransientPointsRealTime(self, filteredPowers):
        # remove the data points at both sides of the transient windows
        if self.measurementInterval <= 0:
            raise ValueError("measurementInterval must be greater than zero.")
        # Number of points to remove on each side of a zero point.
        deltaIndex = math.ceil(
            (self.transientWindowms / 1000) / (2 * self.measurementInterval)
        )

        #vectorLen = len(self.realTimePowers)      
        vectorLen = len(filteredPowers)      
        indicesToFilter = set()

        # Work from the original array, then apply filtering only afterward,
        # so newly set zeroes do not cause a domino effect.
        for index in range(vectorLen):

            if (filteredPowers[index] <= self.data.setThreshold ):
                minInd = max(0,index - deltaIndex)
                maxInd = min(index + deltaIndex +1, vectorLen)
                indicesToFilter.update(range(minInd, maxInd))

        return indicesToFilter

    def reassignData(self):

        print("Applying signature: ", self.signature.signatureString)

        if (self.data.setThreshold != self.data.appliedThreshold):
            self.dataWasReassigned = False
        
        if any(self.data.measuredPower) and not self.dataWasReassigned:
            # retrieve the unmodified copy
            
            self.oldData = copy.deepcopy(self.data)
            #self.data = self.oldData
            self.data = copy.deepcopy(self.oldData)
            #self.tmpData = self.data
            self.tmpData = copy.deepcopy(self.data)
            
            self.tmpData.wavelengthArray = np.zeros(len(self.data.measuredPower))
            self.tmpData.powerSettingArray = np.zeros(len(self.data.measuredPower))

            print('applying threshold: ', self.tmpData.setThreshold)
            self.tmpData.applyThreshold()
            
            self.tmpData.setSignature(self.signature.signatureString)
            self.tmpData.parseSignature()

            self.tmpData.filterTransientPoints(self.transientWindowms, self.measurementInterval)

            print('Field labels: ',self.tmpData.fieldLabels)
            print('Field element count: ',self.tmpData.fieldElemCount)

            peakInd  = -1 # The first peak will be at 0

            self.tmpData.wavelengthCount   = self.tmpData.fieldElemCount[self.tmpData.fieldLabels.index('L')]
            self.tmpData.powerSettingCount = self.tmpData.fieldElemCount[self.tmpData.fieldLabels.index('P')]

            # # Once the data map is ready we can replot the data 
            # # The new data structure has as many elements per row as measurements
            self.structuredData = np.zeros((len(self.tmpData.measuredPower), self.tmpData.wavelengthCount,  self.tmpData.powerSettingCount))
            self.reassignedData = np.zeros((len(self.tmpData.measuredPower), self.tmpData.wavelengthCount))
                        
            indL = 0
            indP = 0
            print('self.data.measuredPowerd inside triggerSignature... ',self.tmpData)
            for point in range(len(self.data.measuredPower)):

                if self.tmpData.measuredPower[point] > 0:
                    # After thresholding the values outside peaks are zero
                    if (point == 0 ) or (self.tmpData.measuredPower[point-1] == 0):

                        peakInd = peakInd + 1

                        if peakInd > 0:
                            if self.order == 'PL':
                                if indL < self.tmpData.wavelengthCount-1:
                                    indL = indL+1
                                else:
                                    indL = 0
                                    if indP < self.tmpData.powerSettingCount-1:
                                        indP = indP+1
                                    else:
                                        indP = 0                                    

                            elif self.order == 'LP':
                                if indP < self.tmpData.powerSettingCount-1:
                                    indP = indP+1
                                else:
                                    indP = 0
                                    if indL<self.tmpData.wavelengthCount-1:
                                        indL = indL+1
                                    else:
                                        indL = 0                                    
                    
                    print('pulse: ', peakInd, 'wavelength: ', self.wavelengths[indL], 'set power: ',self.setPowers[indP])                    
                    
                    if self.wavelengths == self.calibratedWavelengths:                        
                        if(self.dynCorrection):
                            print("Wavelengths are calibrated")
                            self.tmpData.measuredPower[point] = self.tmpData.measuredPower[point] * self.calibrationTable[indL]
                        
                    self.structuredData[point,indL,indP] = self.tmpData.measuredPower[point]
                    self.reassignedData[point,indL] = self.tmpData.measuredPower[point]
                    self.pointers[point, :] = [indL,indP]

                    self.tmpData.wavelengthArray[point]   = self.signature.wavelengths[indL]
                    self.tmpData.powerSettingArray[point] = self.signature.setPowers[indP]
            
            self.displaySortedData()
            self.dataWasReassigned = True
            if(self.dynCorrection):
                self.dataWasRecalibrated = True            
        else:
            print("Please open file or start acquisition")

    def saveSetupToFile(self, fileName):
        fullPath = os.path.join(self.settingsFilePath, fileName)
        print("saving process in  "+fullPath)
        print("Process:")
        if(os.path.isfile(fullPath)):
            print("file already exists. Overwriting content...")
        else:
            print("Creating settings file...")
        with open(fullPath, 'w') as newSettingsFile:
            newSettingsFile.write('Process:\n')
            for name in self.fieldNames:
                value = getattr(self, name)
                newSettingsFile.write(name+'\t'+str(value)+'\n')

    def saveInfoFile(self, infoFilePath, baseFileName):
        fileName = baseFileName + 'info.txt'
        fullPath = os.path.join(infoFilePath, fileName)
        print("saving acquisition information")
        with open(fullPath, 'w') as infoFile:
            for name in ["lightSourceModel", 
                         "lightSourceIdentifier",
                         "setPowers",
                         "wavelengths", 
                         "refWavelength",
                         "calibrationFactors"]:
                value = getattr(self, name)
                infoFile.write(name+'\t'+str(value)+'\n')

    def setupFromFile(self,processFileName):
        # First flush the containers
        # Using the GUI function to empty the old data
        if self.wavelengths:
            for wavelength in range(len(self.wavelengths)):
                self.wavelengthWidget.deleteButton.click()            
        if self.setPowers:
            for setPower in range(len(self.setPowers)):
                self.powerSettingWidget.deleteButton.click()
            
        # Get the new values from the file
        fullPath = os.path.join(self.settingsFilePath,processFileName)
        self.parameterValues = TSVAccess.fieldValuesFromTSV(self.fieldNames, fullPath)

        for name, value in zip(self.fieldNames, self.parameterValues):
            print(name, value)
            setattr(self, name, value)

        self.orderSettingWidget.listDisplay.setCurrentIndex(self.orderSettingWidget.choices.index(self.order))
        self.durationInput.inputEdit.setText(str(self.duration))

        self.measurementIntervalInput.inputEdit.setText(str(self.measurementInterval))

        self.cycleCountInput.inputEdit.setText(str(self.numberOfCycles))

        self.sampleRateInput.inputEdit.setText(str(self.sampleRate))
        self.transientWindowInput.inputEdit.setText(str(self.transientWindowms))
        self.signaturePauseInput.inputEdit.setText(str(self.signaturePause))

        self.setMetadata(self.lightSourceModel,self.lightSourceIdentifier)

        print('Adding wavelengths:')
        for wavelength in DataSignature.stringOrList2Array(self.wavelengths):

            self.wavelengthWidget.inputBox.setText(str(wavelength))
            self.wavelengthWidget.addElement()

        print('Adding set powers:')
        # for setPower in self.setPowers:
        for setPower in DataSignature.stringOrList2Array(self.setPowers):
        
            self.powerSettingWidget.inputBox.setText(str(setPower))
            self.powerSettingWidget.addElement()
        
        self.setupFileWdgt.filePathDisplay.setText(fullPath)

    def openCalibrationWindow(self):
        self.CalibrationWindow  = CalibrationWindow(self.testMode, self.wavelengths, self.runCalibration, self.loadCalibrationFromSensor)
        self.CalibrationWindow.show()
    
    def openMetadataWindow(self):
        self.MetadataWindow  = MetadataWindow()
        self.MetadataWindow.closed.connect(lambda message1, message2: self.setMetadata(message1, message2))
        self.MetadataWindow.show()

    def setMetadata(self, lightSourceModel, lightSourceIdentifier):
        self.lightSourceModel = lightSourceModel        
        self.lightSourceIdentifier = lightSourceIdentifier
        print(self.lightSourceModel, self.lightSourceIdentifier)
        self.metadataBox.setText(str(self.lightSourceModel)+', '+str(self.lightSourceIdentifier))

    def returnValues(self,values):
                
        timePointStr = values[0][:]
        self.realTimePowers = values[1][:] 
        
        self.selectDataStream(timePointStr)
    
    def startStop(self):
        if self.acquiringNow:
            self.manager.finishThreads()
            self.StartButton.setText("Aquire now")
            self.acquiringNow = False
        else:
            self.DataCanvas.axes.clear() # Clear plots before starting
            self.data.flushFile() # we ensure there is no data from a file 
            self.StartButton.setText("stop")
            self.acquiringNow = True
            self.refWavelength = self.acquireLPM()
    


    def acquireLPM(self):
        
        # For real-time reassignment
        self.realTimeLInd = 0
        self.realTimePind = 0
        self.realTimePulse = -1
        self.realTimePoint = 0
        self.timePoints = []
        
        self.acqEventLoop = QEventLoop()
        def acquisitionComplete():
            self.acqEventLoop.quit()

        basefilename =  datetime.now().strftime("%Y%m%d-%H%M_")        
        basefilename = os.path.join(self.defaultDataPath, basefilename)

        self.manager = MeasurementManager(self.device.sensor, self.returnValues)
        # use the values from the GUI
        
        # Use the apropriate calibration reference wavelength:
        currSetWavelength = self.refWavelthInput.getCurrentSelection()
        currSetPower = self.powerSettingWidget.getCurrentSelection()
        self.manager.finished.connect(acquisitionComplete)

        if self.testMode == True:
            runningMode = 'test-standard'
        else:
            runningMode = 'system-standard'

        self.dataFileName = basefilename+'-blindMode.txt'
        self.manager.add_measurement(currSetWavelength, currSetPower, self.dataFileName, self.duration, self.measurementInterval, self.sampleInterval/1000, runningMode)
        self.manager.start_measurements()
        self.acqEventLoop.exec()
        
        # This saves the raw data into a buffer to allow offline reassignment
        self.data.measuredPower = self.acquiredData[1]        
        self.acquiringNow = False

        self.StartButton.setText("Aquire now")
        return currSetWavelength
    
    def convertToSeconds(self,timestampArray):       
        secArray = []

        for element in timestampArray:

            formatStr = "%Y-%m-%d %H:%M:%S.%f"                
            dt = datetime.strptime(element, formatStr)
        
            # Calculate total seconds since the start of the day
            totalSeconds = (
                dt.hour * 3600 +
                dt.minute * 60 +
                dt.second +
                dt.microsecond / 1_000_000  # Convert microseconds to seconds
            )
            secArray.append(totalSeconds)

        return secArray

    def saveDataFile(self, path):
        # Reserved for the re-assigned data. These files will be saved
        # in the "light sources" directory. 
       
        if os.path.isfile(path):
            savePath, baseName = os.path.split(path[:-4])
            basenameWithTimestamp = baseName + datetime.now().strftime("%Y%m%d-%H%M_")
        elif(os.path.isdir(path)):
            savePath = path
            basenameWithTimestamp = datetime.now().strftime("%Y%m%d-%H%M_")

        # Ensure that the destination folder exists
        if not os.path.exists(savePath):
            os.makedirs(savePath, exist_ok=True)

        rawDataFileName = basenameWithTimestamp + 'raw.txt'

        # The block below works if the file list is flushed while starting 
        # a new acquisition
        if self.data.getFile() == []:
            # No file open, get the file from the stream            
            inputFullPath = self.manager.returnFileNames()[-1]        
        else:
            autosavedFile = self.data.getFile()        
            inputFullPath = os.path.join(path,autosavedFile)
                
        outputPathsFilteredData = {}
        
        # Save the originalData

        outputPathRawData = os.path.join(savePath,rawDataFileName)
        print(outputPathRawData)

        if self.dataWasReassigned:
            finalSavePath = os.path.join(savePath, 'Light Sources')
            os.makedirs(finalSavePath, exist_ok=True)
            if self.lightSourceModel:
                finalSavePath = os.path.join(finalSavePath, str(self.lightSourceModel))
                os.makedirs(finalSavePath, exist_ok=True)
                if self.lightSourceIdentifier:
                    finalSavePath = os.path.join(finalSavePath, str(self.lightSourceIdentifier))
                    os.makedirs(finalSavePath, exist_ok=True)
            # Info file
            self.saveInfoFile(finalSavePath, basenameWithTimestamp)
            # All data files sorted by wavelength

            isLinearityRun = (
                not self.splitByPower
                and len(self.setPowers) > 1
            )

            averageStats = {}  # Define once, not once per wavelength.

            for wavelengthInd in range(len(self.signature.wavelengths)):

                filenameIncludingWavelength = basenameWithTimestamp + str(self.signature.wavelengths[wavelengthInd]) + 'nm'

                if self.splitByPower:
                    # Assuming we split differend power settings over files, in principle no systematic  
                    # lineary checks are being carried out.
                    if((self.order == 'PL' and self.duration >= 1800) |
                        (self.order == 'LP' and self.duration / self.signature.powerSettingCount > 1800)
                        ):
                        # Wavelengths interleaved for more than 30 minutes or 
                        # a series of more that 30 minutes per wavelength
                        protocolStr = 'long'
                    else:
                        # For all other cases assume short tests
                        protocolStr = 'short'

                    for powerInd in range(len(self.signature.setPowers)):
                        # build file names using power settings
                        filename3 = filenameIncludingWavelength + '_' + protocolStr + '_' + str(self.setPowers[powerInd]) + '%.txt'
                        outputPathsFilteredData[(wavelengthInd, powerInd)] = os.path.join(finalSavePath,filename3)
                else:
                    # Power settings are not being split over files
                    if(len(self.setPowers)>1):
                        # More than one power setting -> it most be a linearity check
                        protocolStr = 'linear'
                    elif((self.order == 'PL' and self.duration >= 1800) |
                        (self.order == 'LP' and self.duration / self.signature.powerSettingCount > 1800)
                        ):
                        # Wavelengths interleaved for more than 30 minutes or 
                        # a series of more that 30 minuted per wavelength
                        protocolStr = 'long'
                    else:
                        # Like before
                        protocolStr = 'short'
                    
                    if protocolStr == 'linear':
                        # Linearity checks. We accumulate data in a *linear-raw.txt file and
                        # results (after averaging) on a *linear.txt file

                        tmpFileName = filenameIncludingWavelength

                        filenameIncludingWavelength = tmpFileName + '_' + protocolStr + '-raw.txt'
                        # File name for the averaged linearity data
                        outputPathAveraged  = tmpFileName + '_' + protocolStr + '.txt'

                        # key: (wavelength index, power index)
                        # value: [last_timestamp, wavelength, setting, count, mean, M2]
                        #
                        # M2 is used to calculate sample standard deviation incrementally.


                    elif (protocolStr == 'long' or protocolStr == 'short'):
                        filenameIncludingWavelength = filenameIncludingWavelength + '_' + protocolStr + '_' + str(self.setPowers[0]) + '%.txt'
                    
                    #outputPathsFilteredData[(wavelengthInd)]= os.path.join(finalSavePath,filename2)
                    # Linear raw files are stored next to the main raw-data file.
                    # Other filtered files remain in the Light Sources directory.
                    if protocolStr == 'linear':
                        outputPathsFilteredData[wavelengthInd] = os.path.join(savePath, filenameIncludingWavelength)
                    else:
                        outputPathsFilteredData[wavelengthInd] = os.path.join(finalSavePath, filenameIncludingWavelength)
        
        header_written = {key: False for key in outputPathsFilteredData}

        with open(inputFullPath, 'r', newline='') as infile, open(outputPathRawData, 'w+', newline='') as outfileMain:
            reader = csv.reader(infile, delimiter='\t')
            writer1 = csv.writer(outfileMain, delimiter='\t')
            
            # Assuming the first row is the header
            header = next(reader)
            writer1.writerow(header)

            # here a strategy to get rid of the transition points:
            # Due to averaging some power values appear at the slopes 
            # of the detected pulses. They are still above threshold 
            # but far below real power values. The "transition" points 
            # at both ends of each pulse will not be saved.

            isTransitionPoint = False
            prevWavelengthInd = -1
            prevSetPowerInd   = -1

            for row_index, row in enumerate(reader, start=1):

                writer1.writerow(row)

                # For the file split:
                element = row_index - 1
                wavelengthInd = self.pointers[element, 0]
                powerInd      = self.pointers[element, 1]

                # For excluding transitional points ...........................................
                try:
                    nextWavelengthInd = self.pointers[element+1, 0]
                    nextPowerInd   = self.pointers[element+1, 1]
                except:
                    # At the end of the file there are no pints available
                    nextWavelengthInd = wavelengthInd
                    nextPowerInd   = powerInd

                if not np.isnan(wavelengthInd) and not np.isnan(powerInd):
                    wavelengthInd = int(wavelengthInd)
                    powerInd = int(powerInd)
                    
                    if ((wavelengthInd != prevWavelengthInd) or (powerInd != prevSetPowerInd)):
                        # beggining of the pulse
                        isTransitionPoint = True
                    elif ((wavelengthInd != nextWavelengthInd) or (powerInd != nextPowerInd)):
                        # end of the pulse
                        isTransitionPoint = True
                    else:
                        isTransitionPoint = False

                    prevWavelengthInd = wavelengthInd
                    prevSetPowerInd   = powerInd
                    # ..........................................................................

                    print(outputPathsFilteredData)

                    if self.splitByPower:
                        fileKey = (wavelengthInd, powerInd)
                    else:
                        fileKey = wavelengthInd

                    file = outputPathsFilteredData.get(fileKey)

                    with open(file, 'a+', newline='') as outfileFiltered:
                        writer2 = csv.writer(outfileFiltered, delimiter='\t')
                        if not header_written[fileKey]:
                            # Write the header once, but continue processing this first data row.
                            writer2.writerow(header)
                            header_written[fileKey] = True

                        row[1] = str(self.signature.wavelengths[wavelengthInd])
                        row[2] = str(self.signature.setPowers[powerInd])

                        tempValue = float(row[3])

                        if tempValue >= self.data.setThreshold:
                            # Apply calibration before saving and averaging.
                            if self.dataWasRecalibrated:
                                tempValue = self.calibrationTable[wavelengthInd] * tempValue

                            if not isTransitionPoint:
                                row[3] = tempValue
                                writer2.writerow(row)

                                # Only linearity acquisitions produce averages.
                                if isLinearityRun:
                                    statsKey = (wavelengthInd, powerInd)

                                    timestamp = row[0]
                                    wavelength = self.signature.wavelengths[wavelengthInd]
                                    setting = self.signature.setPowers[powerInd]

                                    if statsKey not in averageStats:
                                        # timestamp, wavelength, setting, count, mean, M2
                                        averageStats[statsKey] = [
                                            timestamp,
                                            wavelength,
                                            setting,
                                            1,
                                            tempValue,
                                            0.0
                                        ]
                                    else:
                                        stats = averageStats[statsKey]

                                        # Preserve the last valid measurement time for this group.
                                        stats[0] = timestamp

                                        # Welford online mean and sample-standard-deviation update.
                                        stats[3] += 1
                                        count = stats[3]

                                        delta = tempValue - stats[4]
                                        stats[4] += delta / count
                                        delta2 = tempValue - stats[4]
                                        stats[5] += delta * delta2


        if protocolStr == 'linear':
            # If power ramps are aquired the values with a given intensity are plced together on the 
            # *linear-raw.txt files. To build the linearity curves we need an average value per setting
            print('outputPathAveraged: '+outputPathAveraged)
            with open(os.path.join(finalSavePath,outputPathAveraged), "w", newline="") as outfileAveraged:
                writerAverage = csv.writer(outfileAveraged, delimiter="\t")

                writerAverage.writerow([
                    "timestamp",
                    "wavelength",
                    "setting",
                    "power",
                    "RMS"
                ])

                for statsKey in sorted(averageStats):
                    timestamp, wavelength, setting, count, meanPower, m2 = averageStats[statsKey]

                    # This is sample standard deviation, matching pandas .std()
                    # and the RMS values in your example.
                    if count > 1:
                        rms = sqrt(m2 / (count - 1))
                    else:
                        rms = 0.0

                    writerAverage.writerow([
                        timestamp,
                        wavelength,
                        setting,
                        meanPower,
                        rms
                    ])

        return savePath

    def selectDataStream(self, timeLabels):

        currTimePoint = np.array(self.convertToSeconds(timeLabels))[-1]
        
        if self.timePoints == []:
            self.timeZero = currTimePoint
            self.timePoints.append(0)
        else:
            self.timePoints.append(currTimePoint - self.timeZero)

        if (self.dynReassignment and self.acquiringNow):
            filteredPowers = self.realTimePowers
            indicesToFilter = self.filterTransientPointsRealTime(filteredPowers)
            for index in indicesToFilter:
                filteredPowers[index] = 0
            print("Last filtered power:", filteredPowers[-1])

            _, self.realTimePulse, self.realTimeLInd, self.realTimePind = \
                self.assignCurrPoint(self.realTimePoint, 
                                     self.realTimePulse, 
                                     self.realTimeLInd, 
                                     self.realTimePind, 
                                     filteredPowers[self.realTimePoint]
                                     )
            if self.dynCorrection:
                # Wavelength and power indices only make sense when pulses start (self.realTimePulse >=0)
                correctedPower = filteredPowers[self.realTimePoint]* self.calibrationFactors[self.realTimeLInd]
                self.structuredData[self.realTimePoint,
                                    self.realTimeLInd,
                                    self.realTimePind] = correctedPower
                    
                self.reassignedData[self.realTimePoint,
                                    self.realTimeLInd] = correctedPower

        self.realTimePoint = self.realTimePoint + 1
        self.acquiredData = np.array([self.timePoints, self.realTimePowers])

        # Recalculate the limits for the threshold range
        if len(self.realTimePowers) > 0:
            self.dataLength = len(self.realTimePowers)

            self.minPowserMeasured = min(self.realTimePowers)
            self.maxPowserMeasured = max(self.realTimePowers)
            self.thresholdLine = np.ones(self.dataLength)*self.data.setThreshold

            if self.maxPowserMeasured != self.minPowserMeasured:
                
                newMin = max(0,self.minPowserMeasured*0.9)
                newMax = self.maxPowserMeasured * 1.1

                self.DataCanvas.axes.set_ylim(newMin, newMax)

                self.ThresholdSliderStep = (self.maxPowserMeasured - self.minPowserMeasured) / self.ThresholdSliderSteps            
                self.ThresholdSlider.setMinimum(0)
                self.ThresholdSlider.setMaximum(self.ThresholdSliderSteps)

                self.ThresholdSlider.setSingleStep(1)

                sliderValue = int(
                    self.ThresholdSliderSteps *
                    (self.data.setThreshold - self.minPowserMeasured) /
                    (self.maxPowserMeasured - self.minPowserMeasured)
                )

                sliderValue = max(0, min(self.ThresholdSliderSteps, sliderValue))
                self.ThresholdSlider.setValue(sliderValue)
        
        doNotClearBefore = False
        self.DataCanvas.redraw(self.acquiredData[0, :-1],[self.acquiredData[1, :-1],self.thresholdLine[:-1]], doNotClearBefore)        

        if (self.dynReassignment):
            self.displaySortedDataRealTime()
        
        self.DataCanvas.draw_idle()

    def selectDataFile(self, dataFile):
        
        print(dataFile)
        self.data.setFile(dataFile)
        self.data.loadDataByTag() # This already creates a data map based on the tags on the file

        timePoints = np.array(self.convertToSeconds(self.data.timeStamp))
        timePoints = timePoints - timePoints[0]
        self.acquiredData = np.array([timePoints,self.data.measuredPower])

        if self.data.measuredPower:
            self.dataLength = len(self.data.measuredPower)
            self.minPowserMeasured = min(self.data.measuredPower)
            self.maxPowserMeasured = max(self.data.measuredPower)
            self.ThresholdSliderStep = (self.maxPowserMeasured - self.minPowserMeasured) / self.ThresholdSliderSteps
            self.ThresholdSlider.setMinimum(0)
            self.ThresholdSlider.setMaximum(self.ThresholdSliderSteps)
            self.ThresholdSlider.setSingleStep(self.ThresholdSliderSteps)   
            self.displayMeasData(self.data.appliedThreshold) # Initially 0
            self.dataWasReassigned = False

    def updateDurationAndReplot(self):
        self.duration = self.durationInput.value
        if not self.duration == 0:
            self.updateSignature()

    def updateCyclesAndReplot(self):
        self.numberOfCycles = self.cycleCountInput.value
        if not self.numberOfCycles == 0:
            self.updateSignature()
    def updateTransientWindowAndReplot(self):
        self.transientWindowms = self.transientWindowInput.value

    def updatesampleRateAndReplot(self):
        self.sampleRate = self.sampleRateInput.value
        self.sampleInterval = 1/self.sampleRate
        self.updateSignature()
        
    def updateSignaturePauseAndReplot(self):
        self.signaturePause = self.signaturePauseInput.value
        self.updateSignature()
        
    def updateAcquisitionRateAndReplot(self):
        self.measurementInterval = float(self.measurementIntervalInput.value)
        self.updateSignature()
        
    def updateOrderAndReplot(self):
        self.order = self.orderSettingWidget.currChoice
        self.updateSignature()
        
    def updateWavelengthsAndReplot(self):
        self.wavelengths = self.wavelengthWidget.list

        self.updateSignature()
        # Update the list of wavelengths of choice for acquiring
        # During initialization of some objects this selector 
        # might not be created yet
        if hasattr(self, 'refWavelthInput'):
            self.refWavelthInput.updateList(self.wavelengths)
        
    def updatePowersAndReplot(self):
        self.setPowers = self.powerSettingWidget.list
        print(self.setPowers)
        self.updateSignature()
    
    def setNewThresholdValue(self, newThreshold):

        self.data.setThresholdValue(newThreshold)
        if self.dynReassignment and self.acquiringNow:
            
            self.structuredData = np.zeros((self.signature.readoutCount, self.signature.wavelengthCount, self.signature.powerSettingCount))
            self.reassignedData = np.zeros((self.signature.readoutCount, self.signature.wavelengthCount))
            self.pointers = np.full((self.signature.readoutCount, 2),np.nan)
            
            reasPulseInd = -1
            reasWlthInd  = 0
            reasPrwsInd  = 0

            for element in range(len(self.realTimePowers)):
                _, reasPulseInd, reasWlthInd, reasPrwsInd = \
                    self.assignCurrPoint(
                        element, reasPulseInd, reasWlthInd, reasPrwsInd, 
                        self.realTimePowers[element])

                if reasPulseInd >= 0:
                    if self.dynCorrection:                       
                        # Wavelength and power set indices only make sense from the first pulse (reasPuldeInd >=0)
                        self.structuredData[element,reasWlthInd,reasPrwsInd] = \
                            self.realTimePowers[element] * self.calibrationFactors[reasWlthInd]
                        self.reassignedData[element,reasWlthInd] = self.realTimePowers[element] * self.calibrationFactors[reasWlthInd]
                        element = element+1                        
                    else:
                        # Wavelength and power set indices only make sense from the first pulse (reasPuldeInd >=0)
                        self.structuredData[element,reasWlthInd,reasPrwsInd] = \
                            self.realTimePowers[element]
                        self.reassignedData[element,reasWlthInd] = self.realTimePowers[element]
                        element = element+1

            self.realTimePoint = element
            self.realTimePulse = reasPulseInd
            self.realTimeLInd  = reasWlthInd 
            self.realTimePind  = reasPrwsInd                                

            self.DataCanvas.axes.clear()
            if (self.dynReassignment):
                self.displaySortedDataRealTime()

        elif len(self.data.measuredPower) != 0 or len(self.realTimePowers) != 0:
            self.displayMeasData(self.data.setThreshold)

    @Slot()
    def thresholdChangedOutside(self, thresholdSignal):
        self.setNewThresholdValue(thresholdSignal)

    def thresholdChanged(self,thresholdInput):
        
        if len(self.data.measuredPower) != 0 or self.acquiringNow:
            self.minPowserMeasured = min(self.acquiredData[1,:]) 
            self.maxPowserMeasured = max(self.acquiredData[1,:]) 
        else:
            self.minPowserMeasured = 0
            self.maxPowserMeasured = 1
        
        # To convert the slider position into a meaningful value
        threshold = (thresholdInput/100)*(self.maxPowserMeasured - self.minPowserMeasured) + self.minPowserMeasured        
                
        self.setNewThresholdValue(threshold)

    def displayMeasData(self,newThreshold):
        self.data.setThresholdValue(newThreshold)
        clearBefore = True
        self.thresholdLine = np.ones(self.dataLength)*self.data.setThreshold
        self.DataCanvas.redraw(
            self.acquiredData[0],
            [self.acquiredData[1],self.thresholdLine], 
            clearBefore
        )

    def displaySortedData(self):
        RGB = np.zeros((self.signature.wavelengthCount,3))
        RGB[:,0] = self.signature.Red
        RGB[:,1] = self.signature.Green
        RGB[:,2] = self.signature.Blue

        self.thresholdLine = np.ones(self.dataLength)*self.data.setThreshold
        print('displaySortedData -> displayMeasData(self), with self.setOffset:',self.data.setThreshold)
        self.DataCanvas.axes.clear()
        self.DataCanvas.axes.plot(self.acquiredData[0],self.thresholdLine, color = 'gray', linestyle='dashed')
        self.DataCanvas.axes.plot(self.acquiredData[0],self.acquiredData[1], color = 'white')
        self.DataCanvas.draw()

        for wavelength in range(self.tmpData.wavelengthCount):
            self.reassignedData[self.reassignedData[:, wavelength] == 0, wavelength] = np.nan
            plotColor = (RGB[wavelength,0]/255,RGB[wavelength,1]/255,RGB[wavelength,2]/255)  
            connectedLines = True
            self.DataCanvas.drawOnTop(
                self.acquiredData[0],
                [self.reassignedData[:,wavelength]], 
                plotColor, connectedLines
            )
        if not self.acquiringNow:
            self.DataCanvas.draw()

    def displaySortedDataRealTime(self):
       
        RGB = np.zeros((len(self.wavelengths),3))
        
        RGB[:,0] = self.signature.Red
        RGB[:,1] = self.signature.Green
        RGB[:,2] = self.signature.Blue

        for wavelength in range(self.signature.wavelengthCount):
            for powerSetting in range(self.signature.powerSettingCount):
                plotColor = (RGB[wavelength,0]/255,RGB[wavelength,1]/255,RGB[wavelength,2]/255)
                connectedLines = True

                plotData = self.structuredData[0:len(self.timePoints),wavelength,powerSetting]
                plotData[plotData == 0] = np.nan

                self.DataCanvas.drawOnTop(
                    self.timePoints,
                    [plotData],
                    plotColor, connectedLines
                )

    def updateSignature(self):
        self.signature.setParameters(
            self.wavelengths, self.setPowers, self.numberOfCycles,
            self.measurementInterval, self.sampleRate, self.transientWindowms,
            self.duration, self.signaturePause, self.order
            )
        ###########################################################
        '''
        print('wavelengths: ', self.wavelengths, 
              'set powers: ', self.setPowers, self.numberOfCycles,
              'measurement Interval: ', self.measurementInterval, 
              'sample interval: ', self.self.sampleRate, self.transientWindowms,
              'duration: ', self.duration, 
              'pauses of: ', self.signaturePause, 
              "order of acquisition: ", self.order)
        '''
        ############################################################
        if not (self.wavelengths == [] or self.wavelengths == [0]) and \
            not (self.setPowers == [] or self.setPowers == [0] ) and \
            not (self.duration == 0 or self.sampleInterval == 0) and \
            not self.order == "":
            
            self.signature.calculateSignature()
            self.sigProfile = self.signature.signature
                        
            wavelengthCount = len(self.wavelengths)
            
            if wavelengthCount > 0:
                RGB = np.zeros((wavelengthCount,3))
                RGB[:,0] = self.signature.Red
                RGB[:,1] = self.signature.Green
                RGB[:,2] = self.signature.Blue
                self.SignatureCanvas.axes.clear()
                for wavelength in range(len(self.wavelengths)):
                    plotColor = (RGB[wavelength,0]/255,RGB[wavelength,1]/255,RGB[wavelength,2]/255)
                    timepoints = [self.measurementInterval * timeIndex for timeIndex in range(len(self.sigProfile[wavelength]))]
                    self.SignatureCanvas.axes.plot(timepoints, self.sigProfile[wavelength], color=plotColor)

                    ax = self.SignatureCanvas.axes
                    ax.plot(timepoints, self.sigProfile[wavelength], color=plotColor)
                    ax.set_xlim(0, self.duration)
                    ax.set_xticks(np.arange(0, self.duration+1, self.duration/5))  # ticks every 10 units

                self.SignatureCanvas.draw()
            else:
                print("Nothing to update")

            # Memory allocation for the data according to instructions
            self.structuredData = np.zeros((self.signature.readoutCount, self.signature.wavelengthCount,  self.signature.powerSettingCount))
            self.reassignedData = np.zeros((self.signature.readoutCount, self.signature.wavelengthCount))
            self.pointers = np.full((self.signature.readoutCount, 2),np.nan)

def main(mode):
    app = QApplication([])
    testMode = (mode == 'test')
    appWindow = programGUI(testMode)
    appWindow.show()
    sys.exit(app.exec())
    # Under Windows 11 the desktop themes override components
    # leading to display issues (unreadable text, etc.). Using
    # the system palette resolves this and provides integration 
    # with the rest of the applications:
    Aesthetics.Functions.apply_system_palette(app)

if __name__ == "__main__":
    mode = 'system'
    if len(sys.argv) > 1:
        mode = sys.argv[1]
    main(mode)
